"""Every run is recorded once, without its text, whatever way it ends."""

import asyncio
import dataclasses

import pytest

from adapters.fakes.activity import InMemoryRunLog
from agent.answer import AnswerPipeline
from app.composition import Container, build_container
from app.config import Settings
from ports.run_log import RunRecord
from tests.slice.support import CALLER, build_pipeline, chat_for


async def _container(pipeline: AnswerPipeline) -> tuple[Container, InMemoryRunLog]:
    container = dataclasses.replace(build_container(Settings()), pipeline=pipeline)
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)  # the default storage
    return container, run_log


async def test_a_finished_run_is_recorded() -> None:
    container, run_log = await _container(await build_pipeline(["Đúng [Điều 2]."]))
    events = [event async for event in chat_for(container).stream("hỏi", CALLER)]
    (run,) = run_log.runs.values()
    assert (run.run_id, run.status, run.tool_calls) == (events[0].run_id, "completed", 0)


async def test_a_failed_run_is_recorded_with_its_code() -> None:
    # The default configuration has no index, so retrieval fails.
    container, run_log = await _container(build_container(Settings()).pipeline)
    [event async for event in chat_for(container).stream("hỏi", CALLER)]
    assert [run.status for run in run_log.runs.values()] == ["upstream_error"]


async def test_a_cancelled_run_is_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    pipeline = await build_pipeline(["unused"])
    started = asyncio.Event()

    async def hang(*_: object) -> None:
        started.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(pipeline, "run", hang)
    container, run_log = await _container(pipeline)
    recorded = asyncio.Event()
    record = run_log.record

    async def record_and_signal(run: RunRecord) -> None:
        await record(run)
        recorded.set()

    monkeypatch.setattr(run_log, "record", record_and_signal)
    stream = chat_for(container).stream("hỏi", CALLER)
    await anext(stream)  # run_start: the run is under way
    await started.wait()
    await stream.aclose()  # the client goes away
    async with asyncio.timeout(1):
        await recorded.wait()
    assert [run.status for run in run_log.runs.values()] == ["cancelled"]
