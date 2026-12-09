"""Agentic search with a scripted planner: tool limit, events, budgets and cancellation."""

import asyncio
import re
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch, merge_articles
from agent.answer import AnswerPipeline
from agent.graph import SearchLimits
from agent.planner_prompt import plan_prompt
from agent.tools import GetArticleTool, SearchLawTool, Tool
from events.emitter import RunEmitter
from events.schema import BlockStart, BlockStop, StepBlock
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from retrieval.search import RetrievedArticle, Retriever
from tests.slice.support import CATALOG, LAW_ID, build_pipeline


def search_call(number: int, query: str = "hỏi") -> ToolCall:
    return ToolCall(f"c{number}", "search_law", f'{{"query": "{query}"}}')


def article_call(number: int, article_no: int) -> ToolCall:
    return ToolCall(
        f"c{number}", "get_article", f'{{"article_no": {article_no}, "follow_refs": true}}'
    )


class SlowPlanner(ScriptedLLM):
    """Asks for one search, then never answers the second planning round."""

    def __init__(self) -> None:
        super().__init__([(search_call(1),)])
        self.cancelled = False

    async def choose_tools(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        if self.requests:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        return await super().choose_tools(messages, tools)


async def build_agent(planner: ScriptedLLM, limits: SearchLimits | None = None) -> AgenticSearch:
    retriever: Retriever = (await build_pipeline([])).retriever
    search = SearchLawTool(retriever, top_k=1)
    article = GetArticleTool(CATALOG, {1: [2]}, law_id=LAW_ID, max_refs=3)
    tools: dict[str, Tool] = {"search_law": search, "get_article": article}
    return AgenticSearch(
        planner, tools, retriever, fallback_top_k=2, limits=limits or SearchLimits()
    )


def emitter_for(sink: RecordingEventSink) -> RunEmitter:
    return RunEmitter(sink, FixedClock(datetime(2026, 12, 9, tzinfo=UTC)), run_id="r")


def assert_blocks_closed(sink: RecordingEventSink) -> None:
    started = [e.id for e in sink.events if isinstance(e, BlockStart)]
    stopped = [e.id for e in sink.events if isinstance(e, BlockStop)]
    assert sorted(started) == sorted(stopped)
    assert [e.seq for e in sink.events] == list(range(1, len(sink.events) + 1))


def step_kinds(sink: RecordingEventSink) -> list[str]:
    return [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]


async def test_no_more_than_three_tool_calls_are_run() -> None:
    planner = ScriptedLLM([tuple(search_call(n) for n in range(5))])
    sink = RecordingEventSink()
    outcome = await (await build_agent(planner)).search("hỏi", emitter_for(sink))
    assert len(outcome.tool_calls) == 3
    assert outcome.stop_reason == "tool_limit"
    assert outcome.planner_calls == 1
    assert step_kinds(sink) == ["plan", "search_law", "search_law", "search_law"]
    assert_blocks_closed(sink)


async def test_search_ends_when_the_planner_asks_for_nothing_more() -> None:
    planner = ScriptedLLM([(article_call(1, 1),), "xong"])
    outcome = await (await build_agent(planner)).search("hỏi", emitter_for(RecordingEventSink()))
    assert outcome.stop_reason == "enough"
    assert outcome.planner_calls == 2
    # follow_refs brought article 2 along, and all chunks of article 1 are there.
    assert [a.article_no for a in outcome.articles] == [1, 2]
    assert len(outcome.articles[0].chunks) == 2
    result = planner.requests[1][-1]
    assert result.role == "tool" and result.tool_call_id == "c1" and "một-hai" in result.content


async def test_token_budget_stops_further_planning() -> None:
    planner = ScriptedLLM([(search_call(1),)])
    agent = await build_agent(planner, SearchLimits(max_planner_tokens=1))
    outcome = await agent.search("hỏi", emitter_for(RecordingEventSink()))
    assert outcome.stop_reason == "token_budget"
    assert outcome.planner_calls == 1


async def test_time_budget_keeps_what_was_found_and_closes_blocks() -> None:
    planner = SlowPlanner()
    sink = RecordingEventSink()
    agent = await build_agent(planner, SearchLimits(max_seconds=0.2))
    outcome = await agent.search("hỏi", emitter_for(sink))
    assert outcome.stop_reason == "time_budget"
    assert outcome.articles and not outcome.used_fallback
    assert planner.cancelled
    assert_blocks_closed(sink)


async def test_cancelling_the_run_cancels_the_planner_call() -> None:
    planner = SlowPlanner()
    sink = RecordingEventSink()
    agent = await build_agent(planner)
    task = asyncio.create_task(agent.search("hỏi", emitter_for(sink)))
    await asyncio.sleep(0.2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert planner.cancelled
    assert_blocks_closed(sink)


async def test_failed_planner_falls_back_to_dense_search() -> None:
    sink = RecordingEventSink()
    outcome = await (await build_agent(ScriptedLLM([]))).search("hỏi", emitter_for(sink))
    assert outcome.stop_reason == "planner_error"
    assert outcome.used_fallback and len(outcome.articles) == 2
    assert_blocks_closed(sink)


async def test_invalid_tool_call_is_reported_back_to_the_planner() -> None:
    planner = ScriptedLLM([(ToolCall("c1", "search_law", "{}"),), "xong"])
    outcome = await (await build_agent(planner)).search("hỏi", emitter_for(RecordingEventSink()))
    assert not outcome.tool_calls
    assert planner.requests[1][-1].content == "Lời gọi công cụ không hợp lệ."


def test_prompt_versions_differ_only_in_guidance_and_name_no_article() -> None:
    none, hints, principle = (plan_prompt(v, 3) for v in ("plan-v0", "plan-v1", "plan-v2"))
    role, tool_use = none.split("\n\n")
    for prompt in (hints, principle):
        assert prompt.startswith(role) and prompt.endswith(tool_use)
    assert not any(re.search(r"điều \d", p, re.IGNORECASE) for p in (none, hints, principle))


def test_merge_takes_the_best_of_every_call_first() -> None:
    def found(*numbers: int) -> list[RetrievedArticle]:
        return [RetrievedArticle(no, 1.0, ()) for no in numbers]

    merged = merge_articles([found(1, 2, 3), found(4, 1)])
    assert [a.article_no for a in merged] == [1, 4, 2, 3]


async def test_answer_uses_the_found_articles_and_counts_planner_tokens() -> None:
    planner = ScriptedLLM([(article_call(1, 2),), "xong"])
    agent = await build_agent(planner)
    base = await build_pipeline([])
    answering = ScriptedLLM(["Đúng [Điều 2]."])
    pipeline = AnswerPipeline(base.retriever, answering, top_k=2, agent=agent)
    answer = await pipeline.run("hỏi", emitter_for(RecordingEventSink()))
    assert [c.article_no for c in answer.citations] == [2]
    assert answer.llm_calls == 3
    assert answer.search is not None
    assert answer.usage.input_tokens > answer.search.input_tokens
