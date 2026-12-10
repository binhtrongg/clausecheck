"""Why a search ended, and that the planner reads what it has just fetched uncut."""

import json
from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from agent.agentic import AgenticSearch
from agent.search_run import SearchRun
from events.emitter import RunEmitter
from ports.llm_client import ToolCall
from retrieval.catalog import LawChunk
from tests.slice.test_xref_agent import run_search, search, tool_texts
from tests.slice.test_xref_agentic import searching_42

PREVIEW_CHARS = 1500
SHORT_CHARS = 400


async def test_a_run_over_its_tokens_says_so_even_with_the_search_calls_used_up() -> None:
    container, llm, call = await searching_42(max_search_calls=1, agent_max_planner_tokens=1)
    llm.queue((call,))
    outcome = await run_search(container, RecordingEventSink())
    assert (outcome.stop_reason, outcome.search_limit_reached) == ("token_budget", True)


async def test_only_the_search_cap_is_a_tool_limit() -> None:
    container, llm, call = await searching_42(max_search_calls=1, agent_max_article_reads=0)
    llm.queue((call,))
    outcome = await run_search(container, RecordingEventSink())
    assert (outcome.stop_reason, outcome.search_limit_reached) == ("tool_limit", True)


async def test_the_calculators_round_is_not_charged_to_the_token_budget() -> None:
    container, _, _ = await searching_42(agent_max_planner_tokens=100)
    agent = container.pipeline.agent
    assert isinstance(agent, AgenticSearch)
    clock = FixedClock(datetime(2026, 12, 10, tzinfo=UTC))
    run = SearchRun(RunEmitter(RecordingEventSink(), clock, "r"))
    run.input_tokens, run.calc_round_tokens = 150, 60
    assert agent._finished_because(run) == "enough"


def _call_for(tool: str, chunk: LawChunk) -> ToolCall:
    if tool == "get_article":
        return ToolCall("g", tool, f'{{"article_no": {chunk.article_no}}}')
    # The fake embedder only matches a text with itself.
    return ToolCall("s", tool, json.dumps({"query": chunk.text}, ensure_ascii=False))


@pytest.mark.parametrize("tool", ["search_law", "get_article"])
async def test_a_result_is_whole_in_the_next_round_and_cut_only_later(
    tool: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Every round is over budget, so anything that may be shortened is.
    monkeypatch.setattr("agent.planner_budget.TRIM_AT", 0.0)
    container, llm, _ = await searching_42(agent_max_planner_tokens=100_000)
    chunks = container.catalog.chunks
    chunk = next(c for c in chunks if len(c.text) > PREVIEW_CHARS)
    llm.queue((_call_for(tool, chunk),), (search(2, "x"),), "xong")
    await run_search(container, RecordingEventSink())
    first, later = (tool_texts(request)[0] for request in llm.requests[1:3])
    # What this result is made of: the matched chunk, or every chunk of the article.
    whole = chunk.text
    if tool == "get_article":
        whole = "\n".join(c.text for c in chunks if c.article_no == chunk.article_no)
    assert first.startswith(whole[:PREVIEW_CHARS])
    assert later.startswith(whole[:SHORT_CHARS])
    assert not later.startswith(whole[: SHORT_CHARS + 1])
