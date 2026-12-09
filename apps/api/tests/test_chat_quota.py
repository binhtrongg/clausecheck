"""A chat run takes a use, gives it back on our failures, and counts what it spent."""

import asyncio
import dataclasses

import pytest

from adapters.fakes.activity import InMemoryRunLog
from app.composition import Container, build_container
from app.config import Settings
from events.schema import ErrorEvent, Event, QuotaUpdate
from ports.errors import BudgetExceededError, PortError
from ports.run_log import RunRecord
from tests.slice.support import (
    CALLER,
    ask,
    build_pipeline,
    chat_for,
    open_stream,
    quota_service,
)


async def _events(container: Container, limit: int) -> list[Event]:
    service = chat_for(container, quota_service(limit))
    return await ask(service)


def _remaining(events: list[Event]) -> list[int]:
    return [event.remaining for event in events if isinstance(event, QuotaUpdate)]


def _error(events: list[Event]) -> ErrorEvent:
    (error,) = (event for event in events if isinstance(event, ErrorEvent))
    return error


async def _container(*replies: str) -> Container:
    return dataclasses.replace(
        build_container(Settings()), pipeline=await build_pipeline(list(replies))
    )


async def test_a_run_reports_the_uses_left_right_after_run_start() -> None:
    events = await _events(await _container("Đúng [Điều 2]."), 5)
    assert [event.type for event in events[:2]] == ["run_start", "quota_update"]
    assert _remaining(events) == [4]


async def test_an_exhausted_caller_gets_quota_exceeded_and_no_answer() -> None:
    container = await _container("Đúng [Điều 2].")
    service = chat_for(container, quota_service(1))
    await ask(service)
    events = await ask(service)
    assert [event.type for event in events] == ["run_start", "error"]
    assert (_error(events).code, _error(events).retryable) == ("quota_exceeded", False)
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    assert [run.status for run in run_log.runs.values()] == ["completed", "quota_exceeded"]


@pytest.mark.parametrize(
    ("failure", "code"),
    [(PortError("down"), "upstream_error"), (BudgetExceededError("cap"), "budget_exceeded")],
)
async def test_a_failure_of_ours_gives_the_use_back(
    failure: Exception, code: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    container = await _container("unused")

    async def fail(*_: object) -> None:
        raise failure

    monkeypatch.setattr(container.pipeline, "run", fail)
    events = await _events(container, 3)
    assert _remaining(events) == [2, 3]  # taken, then given back before the error
    assert events[-1].type == "error" and _error(events).code == code


async def test_an_unexpected_error_gives_the_use_back(monkeypatch: pytest.MonkeyPatch) -> None:
    container = await _container("unused")

    async def fail(*_: object) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(container.pipeline, "run", fail)
    events = await _events(container, 3)
    assert (_remaining(events), _error(events).code) == ([2, 3], "internal_error")


async def test_a_cancelled_run_keeps_its_use(monkeypatch: pytest.MonkeyPatch) -> None:
    container = await _container("unused")
    started = asyncio.Event()

    async def hang(*_: object) -> None:
        started.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(container.pipeline, "run", hang)
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    recorded = asyncio.Event()
    record = run_log.record

    async def record_and_signal(run: RunRecord) -> None:
        await record(run)
        if run.status != "running":  # the first record is the start of the run
            recorded.set()

    monkeypatch.setattr(run_log, "record", record_and_signal)
    quota = quota_service(3)
    stream = await open_stream(chat_for(container, quota))
    await anext(stream)
    await started.wait()
    await stream.aclose()
    async with asyncio.timeout(1):
        await recorded.wait()
    assert (await quota.remaining(CALLER.subject, CALLER.address)).questions_remaining == 2


async def test_what_a_failed_run_spent_is_added_to_the_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = await _container("unused")

    async def spend_then_fail(*_: object) -> None:
        container.meter.record(input_tokens=10, cost_usd=0.25, neurons=3.0)
        raise PortError("down")

    monkeypatch.setattr(container.pipeline, "run", spend_then_fail)
    await _events(container, 3)
    total = await container.repositories.daily_cost.get(container.clock.now().date())
    assert (total.usd, total.neurons) == (0.25, 3.0)
