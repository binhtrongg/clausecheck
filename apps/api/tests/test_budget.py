"""The API's spending caps: per request and per day, reported as a final error."""

import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fallback_ocr import FallbackOCR
from adapters.providers.usage import Caps, UsageMeter
from app.composition import api_caps, build_container
from app.config import Settings
from events.schema import ErrorEvent
from ports.errors import BudgetExceededError
from ports.vision_ocr import PageText
from tests.slice.support import ask, build_pipeline, chat_for

NOW = datetime(2026, 12, 8, 20, tzinfo=UTC)
CAPS = Caps(0.5, None, 10_000, daily_usd=1.5)


def _meter(ledger: Path | None = None, now: datetime = NOW) -> UsageMeter:
    return UsageMeter(FixedClock(now), CAPS, ledger)


async def test_concurrent_runs_are_capped_separately() -> None:
    meter = _meter()

    async def one_run() -> float:
        with meter.run_scope() as usage:
            meter.check(usd=0.4)
            meter.record(input_tokens=1, cost_usd=0.4)
            await asyncio.sleep(0)
            return usage.cost_usd

    costs = await asyncio.gather(one_run(), one_run(), one_run())
    assert list(costs) == [0.4, 0.4, 0.4]


def test_one_run_cannot_pass_its_cap() -> None:
    meter = _meter()
    with meter.run_scope():
        meter.record(input_tokens=1, cost_usd=0.5)
        with pytest.raises(BudgetExceededError, match="run"):
            meter.check(usd=0.01)


def test_daily_cap_survives_a_restart_and_resets_the_next_day(tmp_path: Path) -> None:
    ledger = tmp_path / "usage.json"
    with (first := _meter(ledger)).run_scope():
        first.record(input_tokens=1, cost_usd=1.5)
    with pytest.raises(BudgetExceededError, match="today"):
        _meter(ledger).check(usd=0.01)
    _meter(ledger, NOW + timedelta(days=1)).check(usd=0.01)


def test_a_daily_cap_of_zero_refuses_even_the_first_call() -> None:
    meter = UsageMeter(FixedClock(NOW), dataclasses.replace(CAPS, daily_usd=0.0), None)
    with pytest.raises(BudgetExceededError, match="today"):
        meter.check()


def test_api_has_no_lifetime_session_cap() -> None:
    caps = api_caps(Settings())
    assert caps.session_usd is None
    assert caps.daily_usd == Settings().max_daily_usd


class _SpentOCR:
    model_id = "broke"

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        raise BudgetExceededError("cap reached")


async def test_ocr_does_not_fall_back_when_the_budget_is_spent() -> None:
    with pytest.raises(BudgetExceededError):
        await FallbackOCR(_SpentOCR(), _SpentOCR()).extract(b"x", "image/png")


async def test_chat_reports_a_spent_budget_as_not_retryable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline = await build_pipeline(["unused"])

    async def spent(*_: object) -> None:
        raise BudgetExceededError("cap reached")

    monkeypatch.setattr(pipeline, "run", spent)
    container = dataclasses.replace(build_container(Settings()), pipeline=pipeline)
    events = await ask(chat_for(container))
    last = events[-1]
    assert isinstance(last, ErrorEvent)
    assert (last.code, last.retryable) == ("budget_exceeded", False)
