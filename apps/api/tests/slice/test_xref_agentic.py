"""`xref_agentic` (shipping_v2) with a scripted model over the real law: results name what they
refer to, and the planner reads what it chooses. No service is called."""

import sys
from collections.abc import Sequence

import pytest

from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.article_links import ArticleLinks
from agent.planner_budget import PlannerBudget, ToolRead
from agent.tools import ReadArticlesTool
from app.composition import Container, build_container
from app.config import Settings
from events.schema import BlockStart, CitationBlock, StepBlock
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from retrieval.catalog import LawChunk, load_refs
from retrieval.search import RetrievedArticle
from retrieval.xref import reference_graph
from tests.slice.test_step_events import step_story
from tests.slice.test_xref_agent import (
    container_for,
    emitter,
    evaluations,
    run_search,
    tool_texts,
)

ASK = "Tôi làm 8 tháng, lương 10 triệu, bị cắt giảm thì được trợ cấp bao nhiêu?"
CALC = ToolCall(
    "calc",
    "calc_severance",
    '{"kind": "mat_viec", "months_worked": 24, "average_salary_vnd": 10000000}',
)


def read_call(call: int, *numbers: int) -> ToolCall:
    return ToolCall(f"r{call}", "read_articles", f'{{"article_ids": {list(numbers)}}}')


async def searching_42(**overrides: object) -> tuple[Container, ScriptedLLM, ToolCall]:
    """A container and a search call that finds Điều 42: the fake embedder only matches a
    text with itself, so the query is one of the article's own chunks."""
    container, llm = await container_for("shipping_v2", agent_search_top_k=1, **overrides)
    text = next(c.text for c in container.catalog.chunks if c.article_no == 42)
    query = text.replace("\\", " ").replace('"', " ").replace("\n", "\\n")
    return container, llm, ToolCall("s", "search_law", f'{{"query": "{query}"}}')


def citation_numbers(sink: RecordingEventSink) -> list[tuple[int, bool]]:
    blocks = (getattr(e, "block", None) for e in sink.events)
    return [(b.article_no, b.unverified) for b in blocks if isinstance(b, CitationBlock)]


def step_kinds(sink: RecordingEventSink) -> list[str]:
    return [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]


def article_of(number: int, text: str) -> RetrievedArticle:
    chunk = LawChunk(
        chunk_id=f"l:{number}",
        law_id="l",
        article_no=number,
        clause_no=None,
        article_title="T",
        text=text,
    )
    return RetrievedArticle(number, 1.0, (chunk,))


def links_of(settings: Settings, max_links: int = 4) -> ArticleLinks:
    graph = reference_graph(load_refs(settings.articles_file))
    return ArticleLinks(graph, {no: f"T{no}" for no in graph}, max_links=max_links)


def article(number: int) -> RetrievedArticle:
    return RetrievedArticle(number, 1.0, ())


def test_the_links_come_from_the_law_and_skip_what_is_already_known() -> None:
    links = links_of(Settings(profile="shipping_v2"))
    notes, named = links.notes([article(42)], {42})
    assert notes == {42: "Dẫn tới: Điều 44 (T44), Điều 47 (T47)"} and named == (44, 47)
    notes, named = links.notes([article(42), article(47)], {42, 47})
    assert "Điều 47" not in notes[42] and named == (44, 34)
    assert links.notes([article(5)], {5}) == ({}, ())


def test_a_hit_names_at_most_four_articles() -> None:
    _, named = links_of(Settings(profile="shipping_v2")).notes([article(63)], {63})
    assert len(named) == 4


async def test_a_search_result_names_references_without_their_text() -> None:
    container, llm, search = await searching_42()
    llm.queue((search,), "xong")
    outcome = await run_search(container, RecordingEventSink())
    (seen,) = tool_texts(llm.requests[1])
    title = next(c.article_title for c in container.catalog.chunks if c.article_no == 47)
    assert "Dẫn tới: Điều 44 (" in seen and f"Điều 47 ({title})" in seen
    assert "Điều 47. " not in seen
    assert [a.article_no for a in outcome.articles] == [42]
    assert outcome.expanded == ()


async def test_a_named_article_is_read_whole_reported_and_citable() -> None:
    container, llm, search = await searching_42()
    llm.queue((search,), (read_call(1, 47),), "xong", "Theo [Điều 47, khoản 1] và [Điều 99].")
    sink = RecordingEventSink()
    answer = await container.pipeline.run("hỏi", emitter(sink))
    whole = [c.text for c in container.catalog.chunks if c.article_no == 47]
    read = tool_texts(llm.requests[2])[-1]
    assert all(text in read for text in whole)
    (step,) = [row for row in step_story(sink) if row[0] == "read"]
    assert step[1:3] == ("Đang đọc toàn văn Điều 47", "Đã đọc toàn văn Điều 47")
    assert step[5] == [47]
    assert {a.article_no for a in answer.retrieved} == {42, 47}
    assert citation_numbers(sink) == [(47, False), (99, True)]


async def test_unknown_numbers_are_refused_and_the_known_ones_read() -> None:
    container, llm, search = await searching_42()
    llm.queue((search,), (read_call(1, 99, 47),), "xong")
    sink = RecordingEventSink()
    outcome = await run_search(container, sink)
    read = tool_texts(llm.requests[2])[-1]
    assert "Không đọc Điều 99:" in read and "Điều 99. " not in read
    assert {a.article_no for a in outcome.articles} == {42, 47}
    assert [row[5] for row in step_story(sink) if row[0] == "read"] == [[47]]


async def test_a_read_of_only_unknown_numbers_reads_nothing_and_shows_no_step() -> None:
    container, llm, _ = await searching_42()
    llm.queue((read_call(1, 47),), "xong")
    sink = RecordingEventSink()
    outcome = await run_search(container, sink)
    assert tool_texts(llm.requests[1])[0].startswith("Không đọc Điều 47:")
    assert "read" not in step_kinds(sink)
    assert 47 not in {a.article_no for a in outcome.articles}


async def test_reads_cost_no_search_and_have_a_limit_of_their_own() -> None:
    container, llm, search = await searching_42(max_search_calls=1)
    reads = [(read_call(n, no),) for n, no in enumerate((47, 44, 42, 47), start=1)]
    llm.queue((search,), *reads, "xong")
    sink = RecordingEventSink()
    outcome = await run_search(container, sink)
    names = [record.name for record in outcome.tool_calls]
    assert names == ["search_law", *["read_articles"] * 3]
    # The fourth read was dropped, which ends the loop.
    assert len(llm.requests) == 5
    assert evaluations(sink)[-1] == "đã hết lượt tìm, trả lời với căn cứ hiện có"
    assert outcome.stop_reason == "tool_limit"


async def test_reads_alone_do_not_count_as_reaching_the_search_limit() -> None:
    container, llm, search = await searching_42(max_search_calls=2)
    llm.queue((search,), (read_call(1, 47),), "xong")
    outcome = await run_search(container, RecordingEventSink())
    assert outcome.stop_reason == "enough"


async def test_more_than_three_numbers_is_a_bad_call() -> None:
    tool = ReadArticlesTool(article)
    assert tool.parse('{"article_ids": [1, 2, 3, 4]}') is None
    assert tool.parse('{"article_ids": []}') is None
    request = tool.parse('{"article_ids": [2, 2, 1]}')
    assert request is not None and request.article_ids == (2, 1)


async def test_running_out_of_tokens_after_a_read_still_gets_the_calculator() -> None:
    container, llm, search = await searching_42()
    llm.queue("xong")
    await run_search(container, RecordingEventSink(), ASK)
    # The fake counts words as tokens. One more than the first round: the budget survives the
    # search and not the read.
    budget = sum(len(m.content.split()) for m in llm.requests[0]) + 1
    container, llm, search = await searching_42(agent_max_planner_tokens=budget)
    offered: list[list[str]] = []
    choose = llm.choose_tools

    async def record(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> LLMResponse:
        offered.append([tool.name for tool in tools])
        return await choose(messages, tools)

    setattr(llm, "choose_tools", record)  # noqa: B010 - mypy forbids assigning a method
    llm.queue((search,), (read_call(1, 47),), (CALC,))
    outcome = await run_search(container, RecordingEventSink(), ASK)
    assert outcome.stop_reason == "token_budget" and outcome.calculations
    assert offered[-1] == ["calc_severance", "calc_overtime", "calc_leave"]
    assert [r.name for r in outcome.tool_calls] == ["search_law", "read_articles", "calc_severance"]


async def test_the_flag_off_offers_nothing_new() -> None:
    container, llm, search = await searching_42(xref_agentic=False)
    llm.queue((search,), (read_call(1, 47),), "xong")
    sink = RecordingEventSink()
    outcome = await run_search(container, sink)
    assert "Dẫn tới" not in tool_texts(llm.requests[1])[0]
    assert "read_articles" not in llm.requests[0][0].content
    assert "read" not in step_kinds(sink)
    assert 47 not in {a.article_no for a in outcome.articles}


@pytest.mark.parametrize("override", [{"planner": True}, {"agentic": False}, {"xref_expand": True}])
def test_the_flag_needs_the_loop_and_not_the_other_way(override: dict[str, bool]) -> None:
    settings = {"profile": "shipping", "xref_agentic": True, "calc_tools": False, **override}
    with pytest.raises(ValueError, match="xref_"):
        build_container(Settings.model_validate(settings), persist_ledger=False)


async def long_read_container() -> tuple[Container, ScriptedLLM, ToolCall, str]:
    """A budget every round is over, and an article longer than what a shortened result keeps."""
    container, llm, search = await searching_42(agent_max_planner_tokens=100_000)
    whole = "\n".join(c.text for c in container.catalog.chunks if c.article_no == 47)
    assert len(whole) > 400
    return container, llm, search, whole


async def test_what_was_just_read_reaches_the_planner_whole_and_is_cut_a_round_later(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("agent.planner_budget.TRIM_AT", 0.0)
    container, llm, search, whole = await long_read_container()
    llm.queue((search,), (read_call(1, 47),), (read_call(2, 44),), "xong")
    await run_search(container, RecordingEventSink())
    assert tool_texts(llm.requests[2])[1] == whole
    assert tool_texts(llm.requests[3])[1] == whole[:400]


async def test_search_results_are_cut_before_articles_read() -> None:
    budget = PlannerBudget(1000, 1.0, keep_latest=True)
    old_read = ToolRead("r", (article_of(1, "a" * 500),), (), sys.maxsize, whole=True)
    old_search = ToolRead("s", (article_of(2, "b" * 500),), (), 1500)
    messages = [
        ChatMessage("tool", r.text(), tool_call_id=r.call_id) for r in (old_read, old_search)
    ]
    # Over the budget by less than one shortening saves.
    spent = 800 - budget.estimate(messages, ()) + 50
    fitted, _ = budget.fit(messages, (), (old_read, old_search), spent, {})
    assert [len(m.content) for m in fitted] == [500, 400]


@pytest.mark.parametrize(
    ("call", "logged"),
    [
        (read_call(1, 999, 47), "read_articles: refused unknown=[999] not_in_earlier_results=[47]"),
        (ToolCall("g", "get_article", '{"article_no": 999}'), "get_article: refused unknown=[999]"),
    ],
)
async def test_refused_numbers_are_logged_with_why_and_nothing_else(
    call: ToolCall, logged: str, caplog: pytest.LogCaptureFixture
) -> None:
    container, llm, _ = await searching_42()
    llm.queue((call,), "xong")
    await run_search(container, RecordingEventSink(), "bí mật")
    assert logged in caplog.text and "bí mật" not in caplog.text
