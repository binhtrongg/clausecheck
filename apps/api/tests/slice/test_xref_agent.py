"""`xref_expand` end to end with a scripted model over the real law: references are fetched,
they cost no search call, and the labels say what happened. No service is called."""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch, SearchOutcome
from app.composition import Container, build_container
from app.config import PROFILES, Profile, Settings
from events.emitter import RunEmitter
from events.schema import BlockDelta, CitationBlock, StatusDelta
from ingestion.index.law_index import index_law
from ports.errors import PortError
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from tests.slice.support import ask, chat_for
from tests.slice.test_step_events import labels_of, step_story

OUT_OF_SEARCHES = "đã hết lượt tìm, trả lời với căn cứ hiện có"


def read(call: int, article_no: int) -> ToolCall:
    return ToolCall(f"c{call}", "get_article", f'{{"article_no": {article_no}}}')


def search(call: int, query: str = "mất việc") -> ToolCall:
    return ToolCall(f"c{call}", "search_law", f'{{"query": "{query}"}}')


async def container_for(profile: Profile, **overrides: object) -> tuple[Container, ScriptedLLM]:
    settings = Settings.model_validate({"profile": profile, **overrides})
    container = build_container(settings, persist_ledger=False)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    return container, llm


async def expanding_container(**overrides: object) -> tuple[Container, ScriptedLLM]:
    """shipping_v2 with the references fetched for the planner, which it no longer does."""
    flags = {"xref_expand": True, "xref_agentic": False, **overrides}
    return await container_for("shipping_v2", **flags)


def emitter(sink: RecordingEventSink) -> RunEmitter:
    return RunEmitter(sink, FixedClock(datetime(2026, 12, 10, tzinfo=UTC)), "r")


async def run_search(
    container: Container, sink: RecordingEventSink, question: str = "bị cắt giảm"
) -> SearchOutcome:
    agent = container.pipeline.agent
    assert isinstance(agent, AgenticSearch)
    return await agent.search(question, emitter(sink))


def found_ids(sink: RecordingEventSink) -> list[int]:
    deltas = [e.delta for e in sink.events if isinstance(e, BlockDelta)]
    return [no for d in deltas if isinstance(d, StatusDelta) for no in d.article_ids or ()]


def evaluations(sink: RecordingEventSink) -> list[str]:
    return [row[3] for row in step_story(sink) if row[0] == "evaluate"]


def tool_texts(messages: Sequence[ChatMessage]) -> list[str]:
    return [m.content for m in messages if m.role == "tool"]


async def test_finding_article_42_brings_article_47_in() -> None:
    container, llm = await expanding_container()
    llm.queue((read(1, 42),), "xong")
    sink = RecordingEventSink()
    outcome = await run_search(container, sink)
    assert [a.article_no for a in outcome.articles] == [42, 44, 47]
    assert outcome.expanded == (44, 47)
    assert [record.articles for record in outcome.tool_calls] == [(42,)]
    assert found_ids(sink) == [42, 44, 47]
    fetched = step_story(sink)[2]
    assert fetched[0] == "get_article"
    assert fetched[1] == "Đang lấy thêm Điều 44, Điều 47 (được dẫn tới)"
    assert fetched[2] == "Lấy thêm Điều 44, Điều 47 (được dẫn tới)"
    assert fetched[5] == [44, 47]
    # The planner reads what was fetched, with the result of the call that led to it.
    assert "Điều 47" in tool_texts(llm.requests[1])[0]


async def test_fetched_references_use_no_search_call() -> None:
    container, llm = await expanding_container()
    # Four reads fill the budget although the first one also fetched two articles.
    llm.queue(*[(read(n, no),) for n, no in enumerate((42, 5, 6, 7), start=1)], "xong")
    outcome = await run_search(container, RecordingEventSink())
    assert len(outcome.tool_calls) == 4
    assert outcome.stop_reason == "tool_limit"


async def test_references_of_a_fetched_article_are_not_followed() -> None:
    container, llm = await expanding_container()
    llm.queue((read(1, 42),), (read(2, 5),), "xong")
    outcome = await run_search(container, RecordingEventSink())
    # Điều 47 refers to Điều 34, which stays out: 47 was fetched, not searched for.
    assert 34 not in {a.article_no for a in outcome.articles}


async def test_one_call_adds_at_most_three_articles() -> None:
    container, llm = await expanding_container()
    llm.queue((read(1, 63),), "xong")
    outcome = await run_search(container, RecordingEventSink())
    assert len(outcome.expanded) == 3


async def test_the_direct_search_after_a_failed_plan_fetches_references_too() -> None:
    container, llm = await expanding_container()

    async def failing(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> LLMResponse:
        raise PortError("down")

    setattr(llm, "choose_tools", failing)  # noqa: B010 - mypy forbids assigning a method
    # The fake embedder matches a text only with itself, so ask with an article's own words.
    question = next(c.text for c in container.catalog.chunks if c.article_no == 42)
    outcome = await run_search(container, RecordingEventSink(), question)
    assert outcome.used_fallback and 42 in {a.article_no for a in outcome.articles}
    assert outcome.expanded
    assert set(outcome.expanded) <= {a.article_no for a in outcome.articles}


async def test_a_search_wanted_after_the_last_one_is_not_announced_as_coming() -> None:
    container, llm = await container_for("shipping_v2", max_search_calls=2)
    llm.queue((search(1),), (search(2),), (search(3),), "xong")
    sink = RecordingEventSink()
    outcome = await run_search(container, sink)
    assert len(outcome.tool_calls) == 2
    assert evaluations(sink) == ["cần tra thêm", OUT_OF_SEARCHES]
    assert not any("tra thêm" in label for label in labels_of(sink))


async def test_the_number_of_searches_is_logged_without_content(
    caplog: pytest.LogCaptureFixture,
) -> None:
    container, llm = await expanding_container()
    llm.queue((search(1, "lương của tôi"),), "xong")
    with caplog.at_level(logging.INFO):
        await run_search(container, RecordingEventSink())
    assert "search calls: 1 of 4" in caplog.text
    assert "lương của tôi" not in caplog.text


def citation_blocks(sink: RecordingEventSink) -> list[CitationBlock]:
    return [b for e in sink.events if isinstance(b := getattr(e, "block", None), CitationBlock)]


@pytest.mark.parametrize("streaming", [True, False])
async def test_a_citation_of_an_article_not_read_is_marked_and_logged(
    streaming: bool, caplog: pytest.LogCaptureFixture
) -> None:
    container, llm = await expanding_container(streaming=streaming)
    llm.queue((read(1, 42),), "xong", "Bí mật [Điều 47, khoản 1], [Điều 99] và [Điều 98 và 42].")
    sink = RecordingEventSink()
    await container.pipeline.run("hỏi", emitter(sink))
    blocks = [(b.article_no, b.unverified) for b in citation_blocks(sink)]
    assert blocks == [(47, False), (99, True), (98, True)]
    assert "unverified citations: 2, articles [98, 99]" in caplog.text
    assert "Bí mật" not in caplog.text


async def test_an_unverified_citation_is_not_stored_with_the_answer() -> None:
    container, llm = await expanding_container()
    llm.queue((read(1, 42),), "xong", "Theo [Điều 42] và [Điều 99].")
    service = chat_for(container)
    events = await ask(service, "hỏi")
    await service.wait_idle()
    conversation = next(getattr(e, "conversation_id", None) for e in events)
    assert conversation is not None
    stored = await container.repositories.conversations.messages(conversation)
    assert [c.article_no for c in stored[-1].citations] == [42]
    assert stored[-1].article_ids == (42, 44, 47)


def test_the_two_profiles_differ_in_the_number_of_searches() -> None:
    assert Settings(profile="shipping").max_search_calls == 3
    assert Settings(profile="shipping_v2").max_search_calls == 4
    new = ("xref_agentic", "limit_notice", "flag_unverified", "max_search_calls")
    assert not set(new) & set(PROFILES["shipping"])
    off = Settings(profile="shipping")
    assert not off.xref_agentic
    assert (off.xref_expand, off.limit_notice, off.flag_unverified) == (False, False, False)


@pytest.mark.parametrize("override", [{"planner": True}, {"agentic": False, "calc_tools": False}])
def test_expansion_needs_the_agentic_loop(override: dict[str, bool]) -> None:
    settings = {"profile": "shipping", "xref_expand": True, **override}
    with pytest.raises(ValueError, match="xref_expand"):
        build_container(Settings.model_validate(settings), persist_ledger=False)


async def test_with_the_flags_off_shipping_does_what_it_did() -> None:
    container, llm = await container_for("shipping")
    calls = (read(1, 42), search(2), search(3), search(4))
    llm.queue(*[(call,) for call in calls], "Theo [Điều 42] và [Điều 99].")
    sink = RecordingEventSink()
    answer = await container.pipeline.run("hỏi", emitter(sink))
    assert answer.search is not None
    assert (answer.search.expanded, len(answer.search.tool_calls)) == ((), 3)
    assert [row[0] for row in step_story(sink)].count("get_article") == 1
    # The old wording, also for the fourth search, which is then dropped.
    assert evaluations(sink) == ["cần tra thêm"] * 3
    assert [b.article_no for b in citation_blocks(sink)] == [42]
    assert all("unverified" not in e.model_dump_json() for e in sink.events)
    assert "Điều 47. " not in tool_texts(llm.requests[1])[0]
