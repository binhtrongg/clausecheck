"""How long each stage of one run took. Durations only, never content."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime

from ports.run_log import PlanRound, RunTimings

Now = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class StageTimings:
    """One per run. The chat service passes its clock; elsewhere the numbers go unread."""

    def __init__(self, now: Now = _utc_now, started_at: datetime | None = None) -> None:
        self._now = now
        self._started_at = started_at or now()
        self._rounds: list[PlanRound] = []
        self._planner_at: datetime | None = None
        self._answer_at: datetime | None = None
        self._first_text_at: datetime | None = None

    @contextmanager
    def planning(self) -> Iterator[None]:
        """The model call that opens a planning round."""
        began = self._now()
        self._planner_at = self._planner_at or began
        try:
            yield
        finally:
            self._rounds.append(PlanRound(_ms(began, self._now())))

    @contextmanager
    def acting(self) -> Iterator[None]:
        """The tool calls of the round opened last."""
        began = self._now()
        try:
            yield
        finally:
            self._rounds[-1] = replace(self._rounds[-1], act_ms=_ms(began, self._now()))

    def answer_started(self) -> None:
        self._answer_at = self._now()

    def first_text(self) -> None:
        """Called for every piece of answer text; only the first one counts."""
        self._first_text_at = self._first_text_at or self._now()

    def report(self) -> RunTimings:
        start, text_at = self._started_at, self._first_text_at
        answered = self._answer_at is not None and text_at is not None
        return RunTimings(
            total_ms=_ms(start, self._now()),
            before_planner_ms=_ms(start, self._planner_at) if self._planner_at else None,
            rounds=tuple(self._rounds),
            answer_to_first_text_ms=_ms(self._answer_at, text_at) if answered else None,
            first_text_ms=_ms(start, text_at) if text_at else None,
        )


def _ms(began: datetime | None, ended: datetime | None) -> int:
    if began is None or ended is None:
        raise ValueError("a duration needs both ends")
    return int((ended - began).total_seconds() * 1000)
