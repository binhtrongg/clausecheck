"""shipping_v2: the assistant's name, and small talk answered without a search."""

import json
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from eval.runners.shipping_run import shipping_settings

from adapters.fakes.activity import InMemoryRunLog
from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch
from agent.article_links import READ_ADDENDUM
from agent.context import AttachmentMeta, SearchContext
from agent.draft import UNCITED_NOTE
from agent.no_search import (
    NO_SEARCH_NAME,
    OFFTOPIC_ADDENDUM,
    SAFE_REPLIES,
    is_pure_courtesy,
    safe_reply,
)
from agent.persona import ARTICLE_HINT_ADDENDUM, ASSUMPTIONS_ADDENDUM, PERSONA_DAM
from agent.planner_prompt import plan_prompt
from agent.prompts import SYSTEM_PROMPT
from app.composition import Container, build_container
from app.config import PROFILES, Profile, Settings
from events.emitter import RunEmitter
from events.schema import BlockStart, Event, QuotaUpdate, StepBlock, TextDelta
from ingestion.index.law_index import index_law
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from tests.slice.support import ask, chat_for, quota_service

OLD_TOOLS = ["search_law", "get_article", "calc_severance", "calc_overtime", "calc_leave"]
V2_TOOLS = [*OLD_TOOLS, "read_articles"]
GREETING = "Chào bạn, mình là Mr. Đam."
SKIP = ToolCall("c1", NO_SEARCH_NAME, f'{{"reason": "chào", "reply": "{GREETING}"}}')
SEARCH = ToolCall("c2", "search_law", '{"query": "nghỉ phép"}')


async def _container(profile: Profile) -> tuple[Container, ScriptedLLM, list[list[str]]]:
    """The container, its scripted model, and the names of the tools offered at each round."""
    container = build_container(Settings(profile=profile), persist_ledger=False)
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    offered: list[list[str]] = []
    choose = llm.choose_tools

    async def record(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> LLMResponse:
        offered.append([tool.name for tool in tools])
        return await choose(messages, tools)

    setattr(llm, "choose_tools", record)  # noqa: B010 - mypy forbids assigning a method
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=container.pipeline.retriever.law_id,
    )
    return container, llm, offered


def _emitter(sink: RecordingEventSink) -> RunEmitter:
    return RunEmitter(sink, FixedClock(datetime(2026, 12, 10, tzinfo=UTC)), "r")


def _step_kinds(events: Sequence[Event]) -> list[str]:
    return [
        e.block.kind for e in events if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]


def _text(events: Sequence[Event]) -> str:
    deltas = (getattr(e, "delta", None) for e in events)
    return "".join(d.text for d in deltas if isinstance(d, TextDelta))


def test_v2_is_the_frozen_profile_plus_its_own_flags() -> None:
    added = {
        "persona_dam": True,
        "offtopic_skip": True,
        "followup_context": True,
        "xref_agentic": True,
        "calc_assumptions": True,
        "limit_notice": True,
        "flag_unverified": True,
        "max_search_calls": 4,
        "reserve_calc_round": True,
        "user_article_hint": True,
    }
    assert PROFILES["shipping_v2"] == {**PROFILES["shipping"], **added}
    assert not set(added) & set(PROFILES["shipping"])


async def test_with_the_flags_off_the_prompts_and_tools_are_what_they_were() -> None:
    container, llm, offered = await _container("shipping")
    llm.queue("xong", "Theo [Điều 2].")
    await container.pipeline.run("hỏi", _emitter(RecordingEventSink()))
    plan, answer = llm.requests
    assert plan[0].content == plan_prompt("plan-v0", 3, True, 2)
    assert answer[0].content == SYSTEM_PROMPT
    assert offered == [OLD_TOOLS]


async def test_with_the_flags_on_the_text_is_appended_and_the_tool_offered_once() -> None:
    container, llm, offered = await _container("shipping_v2")
    llm.queue((SEARCH,), "xong", "Theo [Điều 2].")
    await container.pipeline.run("nghỉ phép?", _emitter(RecordingEventSink()))
    plan, _, answer = llm.requests
    base = plan_prompt("plan-v0", 4, True, 2)
    read = READ_ADDENDUM.format(max_calls=3)
    hint = ARTICLE_HINT_ADDENDUM
    assert plan[0].content == f"{base}\n\n{PERSONA_DAM}\n\n{OFFTOPIC_ADDENDUM}\n\n{read}\n\n{hint}"
    assert answer[0].content == f"{SYSTEM_PROMPT}\n\n{PERSONA_DAM}\n\n{ASSUMPTIONS_ADDENDUM}"
    # Not offered once something was searched.
    assert offered == [[*V2_TOOLS, NO_SEARCH_NAME], V2_TOOLS]


async def test_small_talk_takes_one_call_and_shows_no_step_and_no_warning() -> None:
    container, llm, _ = await _container("shipping_v2")
    llm.queue((SKIP,))
    sink = RecordingEventSink()
    answer = await container.pipeline.run("xin chào", _emitter(sink))
    assert (answer.llm_calls, len(llm.requests)) == (1, 1)
    assert _step_kinds(sink.events) == []
    assert _text(sink.events) == GREETING
    assert UNCITED_NOTE not in _text(sink.events)
    assert (answer.citations, answer.retrieved) == ((), ())
    assert answer.search is not None and answer.search.intent == NO_SEARCH_NAME
    assert [e.type for e in sink.events][-2:] == ["run_delta", "run_stop"]


async def test_a_search_asked_for_in_the_same_round_wins() -> None:
    container, llm, _ = await _container("shipping_v2")
    llm.queue((SKIP, SEARCH), "xong", "Theo [Điều 2].")
    sink = RecordingEventSink()
    answer = await container.pipeline.run("chào, nghỉ phép?", _emitter(sink))
    assert answer.search is not None and answer.search.reply is None
    assert _step_kinds(sink.events)[:2] == ["plan", "search_law"]


async def test_unreadable_arguments_do_not_end_the_turn() -> None:
    container, llm, _ = await _container("shipping_v2")
    llm.queue((ToolCall("c1", NO_SEARCH_NAME, '{"reason": "x"}'),), "xong", "Theo [Điều 2].")
    answer = await container.pipeline.run("xin chào", _emitter(RecordingEventSink()))
    assert answer.search is not None and answer.search.reply is None


async def test_law_content_without_a_search_or_the_tool_still_gets_the_warning() -> None:
    container, llm, _ = await _container("shipping_v2")
    llm.queue("xong", "Bạn được nghỉ 12 ngày.")
    sink = RecordingEventSink()
    await container.pipeline.run("nghỉ phép?", _emitter(sink))
    assert UNCITED_NOTE in _text(sink.events)


@pytest.mark.parametrize(
    "reply",
    [
        "Xem Điều 98 nhé.",
        "Theo khoản 2 thì được.",
        "Bộ luật số 45/2019/QH14 quy định.",
        "Bộ luật Lao động 2012 nói vậy.",
        unicodedata.normalize("NFD", "xem điều 98"),
    ],
)
async def test_a_reply_naming_law_without_a_search_is_replaced(
    reply: str, caplog: pytest.LogCaptureFixture
) -> None:
    container, llm, _ = await _container("shipping_v2")
    arguments = json.dumps({"reason": "x", "reply": reply})
    llm.queue((ToolCall("c1", NO_SEARCH_NAME, arguments),))
    sink = RecordingEventSink()
    await container.pipeline.run("xin chào", _emitter(sink))
    assert _text(sink.events) in SAFE_REPLIES
    assert "replaced" in caplog.text and reply not in caplog.text


def test_the_safe_replies_and_the_law_s_own_name_pass_the_check() -> None:
    named = "Mình tra Bộ luật Lao động 2019 (văn bản hợp nhất 18/VBHN-VPQH)."
    for reply in (named, *SAFE_REPLIES):
        assert safe_reply(reply) == reply


async def test_the_tool_is_left_out_when_a_file_is_attached() -> None:
    container, llm, offered = await _container("shipping_v2")
    llm.queue("xong")
    agent = container.pipeline.agent
    assert isinstance(agent, AgenticSearch)
    context = SearchContext((), (AttachmentMeta(1, 100),), ())
    await agent.search("xin chào", _emitter(RecordingEventSink()), context)
    assert offered == [V2_TOOLS]
    read = READ_ADDENDUM.format(max_calls=3)
    base = plan_prompt("plan-v0", 4, True, 2)
    assert llm.requests[0][0].content == f"{base}\n\n{read}\n\n{ARTICLE_HINT_ADDENDUM}"


@pytest.mark.parametrize(
    "message",
    ["cảm ơn", "Cảm ơn bạn nhiều nhé!", "ok cảm ơn", "tạm biệt Đam", "xin chào 😊", "thanks"],
)
def test_a_bare_courtesy_is_recognised(message: str) -> None:
    assert is_pure_courtesy(message)


@pytest.mark.parametrize(
    "message",
    [
        "còn gì nữa không?",
        "vậy thì sao?",
        "ok",
        "giải thích thêm",
        "ví dụ đi",
        "thế còn người khác?",
        "cảm ơn, còn thử việc?",
        "chào bạn, tôi bị sa thải thì sao",
    ],
)
def test_anything_more_than_a_courtesy_is_not_one(message: str) -> None:
    assert not is_pure_courtesy(message)


@pytest.mark.parametrize(("question", "offered_tool"), [("ví dụ đi", False), ("cảm ơn", True)])
async def test_in_a_conversation_only_a_courtesy_may_skip_the_search(
    question: str, offered_tool: bool
) -> None:
    container, llm, offered = await _container("shipping_v2")
    llm.queue("xong")
    agent = container.pipeline.agent
    assert isinstance(agent, AgenticSearch)
    history = (ChatMessage("user", "hỏi"), ChatMessage("assistant", "đáp [Điều 2]"))
    context = SearchContext(history, (), ())
    await agent.search(question, _emitter(RecordingEventSink()), context)
    assert (NO_SEARCH_NAME in offered[0]) is offered_tool


async def test_small_talk_does_not_use_up_a_daily_question_and_is_counted() -> None:
    container, llm, _ = await _container("shipping_v2")
    llm.queue((SKIP,), (SKIP,))
    service = chat_for(container, quota_service(1))
    for _ in range(2):
        events = await ask(service, "xin chào")
        remaining = [e.remaining for e in events if isinstance(e, QuotaUpdate)]
        assert remaining == [0, 1]
        assert events[-1].type == "run_stop"
    await service.wait_idle()
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    assert [run.intent for run in run_log.runs.values()] == [NO_SEARCH_NAME] * 2


@pytest.mark.parametrize("override", [{"agentic": False, "calc_tools": False}, {"planner": True}])
def test_the_skip_needs_the_agentic_loop(override: dict[str, bool]) -> None:
    with pytest.raises(ValueError, match="offtopic_skip"):
        build_container(Settings.model_validate({"profile": "shipping_v2", **override}))


def test_the_eval_runner_measures_v1_unless_v2_is_asked_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLAUSECHECK_GENERATOR_PROVIDER", "deepseek")
    monkeypatch.setenv("CLAUSECHECK_EMBEDDER_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLAUSECHECK_PERSONA_DAM", "true")
    default = shipping_settings()
    assert (default.profile, default.persona_dam, default.offtopic_skip) == (
        "shipping",
        False,
        False,
    )
    newer = shipping_settings(profile="shipping_v2")
    assert (newer.persona_dam, newer.offtopic_skip) == (True, True)
