"""What a run leaves for later comparison: stage durations and the token counts of each call."""

import dataclasses
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from adapters.fakes.activity import InMemoryRunLog
from adapters.fakes.clock import FixedClock
from adapters.fakes.daily_cost import InMemoryDailyCostRepository
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from agent.answer import AnswerPipeline
from agent.timings import StageTimings
from app.composition import Container, build_container
from app.config import Settings
from ports.run_log import PlanRound, RunRecord, RunTimings
from ports.usage_meter import LlmCall
from tests.slice.support import ask, build_pipeline, chat_for
from tests.slice.test_xref_agentic import searching_42

START = datetime(2026, 12, 10, tzinfo=UTC)
MS = timedelta(milliseconds=1)
SECRET = "câu hỏi riêng tư"


def test_each_stage_is_measured_on_its_own() -> None:
    clock = FixedClock(START)
    timings = StageTimings(clock.now)
    clock.advance(10 * MS)
    for llm, act in ((100, 20), (50, 0)):
        with timings.planning():
            clock.advance(llm * MS)
        with timings.acting():
            clock.advance(act * MS)
    timings.answer_started()
    clock.advance(30 * MS)
    timings.first_text()
    clock.advance(5 * MS)
    timings.first_text()  # later pieces do not move it
    assert timings.report() == RunTimings(
        total_ms=215,
        before_planner_ms=10,
        rounds=(PlanRound(100, 20), PlanRound(50, 0)),
        answer_to_first_text_ms=30,
        first_text_ms=210,
    )


async def test_an_agentic_run_records_its_rounds_without_any_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    container, llm, search = await searching_42()
    llm.queue((search,), "xong", "Theo [Điều 42].")
    await ask(chat_for(container), SECRET)
    (run,) = _runs(container)
    assert run.timings is not None
    assert len(run.timings.rounds) == 2
    assert None not in (run.timings.before_planner_ms, run.timings.answer_to_first_text_ms)
    assert f"run {run.run_id} timings:" in caplog.text and SECRET not in caplog.text


async def test_the_run_log_and_the_daily_cost_keep_the_cache_counts() -> None:
    usage = {
        "prompt_tokens": 100,
        "completion_tokens": 5,
        "prompt_cache_hit_tokens": 64,
        "prompt_cache_miss_tokens": 36,
    }
    choice = {"message": {"content": "Đúng [Điều 2]."}, "finish_reason": "stop"}
    reply = httpx.Response(200, json={"choices": [choice], "usage": usage})
    container = build_container(Settings(), persist_ledger=False)
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: reply))
    chat = DeepSeekChat(
        ProviderHttp(client, backoff_s=0),
        container.meter,
        FixedClock(START),
        base_url="http://ds",
        model_id="m",
        price=TokenPrice(input=1.0, output=1.0),
        max_output_tokens=9,
    )
    retriever = (await build_pipeline([])).retriever
    pipeline = AnswerPipeline(retriever, DeepSeekLLM(chat), top_k=2)
    container = dataclasses.replace(container, pipeline=pipeline)
    await ask(chat_for(container))
    (run,) = _runs(container)
    assert run.llm_calls == (LlmCall(100, 5, 64),)
    assert (run.cache_hit_tokens, run.cache_miss_tokens) == (64, 36)
    daily = container.repositories.daily_cost
    assert isinstance(daily, InMemoryDailyCostRepository)
    total = await daily.get(container.clock.now().date())
    assert (total.cache_hit_tokens, total.cache_miss_tokens) == (64, 36)


def _runs(container: Container) -> list[RunRecord]:
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    return list(run_log.runs.values())
