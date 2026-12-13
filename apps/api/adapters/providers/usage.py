"""Counts tokens, money and neurons, and refuses to call once a cap is reached.

The session total and the spend of the current UTC day are kept on disk, so the caps hold
across restarts. Delete the ledger file to start a new session (the daily counts go with it).
The run cap applies to the current `run_scope`, or to the whole process outside of one.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from ports.clock import Clock
from ports.errors import BudgetExceededError
from ports.usage_meter import LlmCall, RunUsage


@dataclass(frozen=True)
class Caps:
    run_usd: float
    session_usd: float | None  # None for a long-lived server, which uses daily_usd instead
    daily_neurons: float
    daily_usd: float | None = None


class _Ledger(BaseModel):
    session_usd: float = 0.0
    neuron_day: date | None = None  # the day of both daily counts
    neurons: float = 0.0
    day_usd: float = 0.0
    # Prompt tokens of the day by cache outcome; absent from older ledger files.
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0


class UsageMeter:
    def __init__(self, clock: Clock, caps: Caps, ledger_file: Path | None) -> None:
        self._clock = clock
        self.caps = caps
        self._file = ledger_file
        self._process_run = RunUsage()
        # A context variable, so concurrent requests sharing the adapters count separately.
        self._scoped_run: ContextVar[RunUsage | None] = ContextVar("run_usage", default=None)
        self._ledger = (
            _Ledger.model_validate_json(ledger_file.read_text(encoding="utf-8"))
            if ledger_file and ledger_file.exists()
            else _Ledger()
        )

    @property
    def run(self) -> RunUsage:
        return self._scoped_run.get() or self._process_run

    @contextmanager
    def run_scope(self) -> Iterator[RunUsage]:
        """Count one run on its own; tasks started inside inherit the same count."""
        usage = RunUsage()
        token = self._scoped_run.set(usage)
        try:
            yield usage
        finally:
            self._scoped_run.reset(token)

    @property
    def session_usd(self) -> float:
        return self._ledger.session_usd

    def restore_day(self, day: date, usd: float, neurons: float) -> None:
        """Start the day's counts from the database, so a restart does not forget them."""
        self._ledger = _Ledger(
            session_usd=self.session_usd, neuron_day=day, neurons=neurons, day_usd=usd
        )

    def neurons_today(self) -> float:
        return self._ledger.neurons if self._is_today() else 0.0

    def usd_today(self) -> float:
        return self._ledger.day_usd if self._is_today() else 0.0

    def _is_today(self) -> bool:
        return self._ledger.neuron_day == self._clock.now().date()

    def check(self, *, usd: float = 0.0, neurons: float = 0.0) -> None:
        """Raise if spending this much more would break a cap.

        A cap of 0 refuses every call, even the first one, so that setting it is a stop switch.
        """
        checks = (
            ("run cost (USD)", self.run.cost_usd + usd, self.caps.run_usd),
            ("session cost (USD)", self.session_usd + usd, self.caps.session_usd),
            ("neurons today", self.neurons_today() + neurons, self.caps.daily_neurons),
            ("cost today (USD)", self.usd_today() + usd, self.caps.daily_usd),
        )
        for name, total, cap in checks:
            if cap is not None and (total > cap or cap == 0):
                raise BudgetExceededError(f"{name} would reach {total:.4f}, cap {cap}")

    def record(
        self,
        *,
        input_tokens: int,
        cost_usd: float,
        output_tokens: int = 0,
        neurons: float = 0.0,
        estimated: bool = False,
    ) -> None:
        self.run.requests += 1
        self.run.estimated_requests += int(estimated)
        self.run.input_tokens += input_tokens
        self.run.output_tokens += output_tokens
        self.run.cost_usd += cost_usd
        self.run.neurons += neurons
        before = self._ledger if self._is_today() else _Ledger()
        self._ledger = _Ledger(
            session_usd=self.session_usd + cost_usd,
            neuron_day=self._clock.now().date(),
            neurons=self.neurons_today() + neurons,
            day_usd=self.usd_today() + cost_usd,
            cache_hit_tokens=before.cache_hit_tokens,
            cache_miss_tokens=before.cache_miss_tokens,
        )
        self._save()

    def record_llm_call(self, call: LlmCall, *, cost_usd: float, estimated: bool = False) -> None:
        """Like `record`, and keeps how much of the prompt the provider had cached."""
        self.record(
            input_tokens=call.input_tokens,
            output_tokens=call.output_tokens,
            cost_usd=cost_usd,
            estimated=estimated,
        )
        self.run.llm_calls.append(call)
        self._ledger.cache_hit_tokens += call.cache_hit_tokens
        self._ledger.cache_miss_tokens += call.cache_miss_tokens
        self._save()

    def _save(self) -> None:
        if self._file:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(self._ledger.model_dump_json(), encoding="utf-8")
