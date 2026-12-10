"""Spacing, waiting and retrying of judge calls, shared by every worker of a run."""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from ports.errors import ProviderBusyError, RateLimitedError
from ports.llm_client import ChatMessage, LLMClient, LLMResponse


class WaitLimitReached(Exception):
    """The run would wait longer in all than it was allowed to."""


@dataclass(frozen=True)
class Timer:
    now: Callable[[], float] = time.monotonic
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int
    backoff_s: float
    max_backoff_s: float
    quota_streak: int
    quota_pause_s: float

    def delay(self, attempt: int, retry_after: float | None, jitter: float) -> float:
        """The provider's wish if it said one, else exponential backoff; `jitter` is 0..1."""
        if retry_after is not None:
            return retry_after
        ceiling = min(self.max_backoff_s, self.backoff_s * 2.0 ** (attempt - 1))
        return ceiling * (0.5 + jitter / 2)


class Pacer:
    """When the next call may start. A hold applies to every worker, so none hammers on."""

    def __init__(self, min_interval_s: float, max_wait_s: float | None, timer: Timer) -> None:
        self.timer = timer
        self._interval = min_interval_s
        self._max_wait = max_wait_s
        self._held_until = 0.0
        self._last_start: float | None = None
        self.waited_s = 0.0

    def hold(self, delay: float) -> None:
        now = self.timer.now()
        until = now + delay
        # Overlapping holds of two workers are one wait, not two.
        added = max(0.0, until - max(now, self._held_until))
        if self._max_wait is not None and self.waited_s + added > self._max_wait:
            raise WaitLimitReached(f"waiting would pass the limit of {self._max_wait:.0f} s")
        self.waited_s += added
        self._held_until = max(self._held_until, until)

    async def turn(self) -> None:
        while True:
            now = self.timer.now()
            earliest = self._held_until
            if self._last_start is not None:
                earliest = max(earliest, self._last_start + self._interval)
            if earliest <= now:
                self._last_start = now
                return
            await self.timer.sleep(earliest - now)


@dataclass
class Quota:
    """Rate limiting across samples: which ones met it since the last call that went through."""

    policy: RetryPolicy
    on_pause: Callable[[float], None]
    on_resume: Callable[[], None]
    hits: int = 0
    _streak: set[str] = field(default_factory=set)
    _paused: bool = False

    def limited(self, sample: str) -> bool:
        """Count a 429; True when so many samples in a row met one that a long pause is due."""
        self.hits += 1
        self._streak.add(sample)
        if len(self._streak) < self.policy.quota_streak:
            return False
        self._streak.clear()
        return True

    def pause(self, seconds: float) -> None:
        self._paused = True
        self.on_pause(seconds)

    def passed(self) -> None:
        self._streak.clear()
        if self._paused:
            self._paused = False
            self.on_resume()


class PacedLLM:
    """The judge's model for ONE sample: its retries are counted per sample.

    Retrying the single call keeps the correction rounds the sample has already paid for.
    """

    def __init__(
        self,
        llm: LLMClient,
        sample: str,
        pacer: Pacer,
        quota: Quota,
        random_source: Callable[[], float] = random.random,
    ) -> None:
        self._llm = llm
        self.model_id = llm.model_id
        self._sample = sample
        self._pacer = pacer
        self._quota = quota
        self._random = random_source
        self._retries = 0

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        while True:
            await self._pacer.turn()
            try:
                response = await self._llm.complete(messages)
            except ProviderBusyError as exc:
                self._back_off(exc)
                continue
            self._quota.passed()
            return response

    def _back_off(self, error: ProviderBusyError) -> None:
        """Hold the run, then let the caller try again; raise when the sample has no try left."""
        policy = self._quota.policy
        delay = policy.delay(self._retries + 1, error.retry_after, self._random())
        long_pause = isinstance(error, RateLimitedError) and self._quota.limited(self._sample)
        if long_pause:
            delay = max(delay, policy.quota_pause_s)
        self._pacer.hold(delay)
        if long_pause:
            self._quota.pause(delay)
        if self._retries >= policy.max_retries:
            raise error
        self._retries += 1
