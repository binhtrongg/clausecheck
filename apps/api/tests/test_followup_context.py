"""followup_context: the planner learns what a follow-up refers to, and nothing more."""

from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.context import Recall, RunContext
from agent.followup import (
    CONTEXT_MAX_CHARS,
    QUESTION_MAX_CHARS,
    SUMMARY_MAX_CHARS,
    clip,
    planner_input,
)
from app.composition import Container, build_container
from app.config import PROFILES, Settings
from app.conversation.history import build_recall
from events.emitter import RunEmitter
from ingestion.index.law_index import index_law
from ports.conversation_repository import CitationRef, MessageRecord, MessageRole
from ports.llm_client import ChatMessage, LLMResponse, ToolCall, ToolSpec
from tests.slice.support import ask, chat_for

HISTORY = (
    ChatMessage("user", "trợ cấp thôi việc thế nào?"),
    ChatMessage("assistant", "Mỗi năm nửa tháng lương [Điều 46]."),
)


RECALL = Recall(
    ("tôi làm 3 năm lương 10 triệu", "trợ cấp thôi việc thế nào?"),
    (46, 47),
    "Mỗi năm nửa tháng lương [Điều 46].",
)


class Planner:
    """What the planner was sent and offered."""

    def __init__(self) -> None:
        self.messages: list[list[ChatMessage]] = []
        self.tools: list[list[ToolSpec]] = []


async def _container(**settings: bool) -> tuple[Container, Planner]:
    container = build_container(
        Settings.model_validate({"profile": "shipping_v2", **settings}), persist_ledger=False
    )
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=container.pipeline.retriever.law_id,
    )
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    seen = Planner()
    choose = llm.choose_tools

    async def record(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> LLMResponse:
        seen.messages.append(list(messages))
        seen.tools.append(list(tools))
        return await choose(messages, tools)

    setattr(llm, "choose_tools", record)  # noqa: B010 - mypy forbids assigning a method
    return container, seen


async def _run(container: Container, question: str, history: Sequence[ChatMessage] = ()) -> None:
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    llm.queue("xong", "Theo [Điều 2].")
    emitter = RunEmitter(RecordingEventSink(), FixedClock(datetime(2026, 12, 10, tzinfo=UTC)), "r")
    context = RunContext(recall=RECALL) if history else RunContext()
    await container.pipeline.run(question, emitter, history, context)


def test_only_v2_turns_the_context_on() -> None:
    assert PROFILES["shipping_v2"]["followup_context"] is True
    assert "followup_context" not in PROFILES["shipping"]
    assert Settings(profile="shipping").followup_context is False


async def test_without_history_the_prompt_and_tools_are_the_same_with_the_flag_on_or_off() -> None:
    on, seen_on = await _container()
    off, seen_off = await _container(followup_context=False)
    await _run(on, "nghỉ phép?")
    await _run(off, "nghỉ phép?")
    assert seen_on.messages == seen_off.messages
    assert seen_on.tools == seen_off.tools
    assert seen_on.messages[0][-1].content == "nghỉ phép?"


async def test_with_history_the_planner_gets_the_previous_turn_and_its_articles() -> None:
    container, seen = await _container()
    await _run(container, "ví dụ đi", HISTORY)
    system, user = seen.messages[0]
    assert "trợ cấp thôi việc thế nào?" in user.content
    assert "3 năm lương 10 triệu" in user.content
    assert "Mỗi năm nửa tháng lương" in user.content
    assert "Điều 46, Điều 47" in user.content
    assert user.content.endswith("Câu hỏi hiện tại: ví dụ đi")
    assert "trợ cấp" not in system.content


async def test_with_the_flag_off_history_changes_nothing_for_the_planner() -> None:
    container, seen = await _container(followup_context=False)
    await _run(container, "ví dụ đi", HISTORY)
    assert seen.messages[0][-1].content == "ví dụ đi"


def test_what_is_copied_is_cut_at_a_word_and_stays_within_the_budget() -> None:
    assert clip("một hai ba", 7) == "một hai"
    assert clip("x" * 500, QUESTION_MAX_CHARS) == "x" * QUESTION_MAX_CHARS
    recall = Recall(("chữ " * 500,), (), "đáp " * 500)
    text = planner_input("thế còn?", recall)
    assert text.count("chữ ") <= QUESTION_MAX_CHARS // 4 + 1
    assert text.count("đáp ") <= SUMMARY_MAX_CHARS // 4 + 1


def test_over_the_budget_the_oldest_messages_go_first() -> None:
    questions = tuple(f"tin{n} " + "dài " * 150 for n in range(1, 5))
    text = planner_input("q", Recall(questions, tuple(range(1, 221)), "đáp " * 100))
    context = text.split("\n\nCâu hỏi hiện tại:")[0]
    assert len(context) <= CONTEXT_MAX_CHARS
    assert "tin1 " not in context and "tin4 " in context


def _record(
    run: int,
    role: MessageRole,
    content: str,
    *,
    cited: tuple[int, ...] = (),
    found: tuple[int, ...] = (),
) -> MessageRecord:
    return MessageRecord(
        f"{run}{role}",
        "c",
        f"r{run}",
        role,
        content,
        "complete",
        datetime(2026, 12, 10, tzinfo=UTC),
        tuple(CitationRef("law", number) for number in cited),
        found,
    )


def test_what_is_remembered_comes_from_the_whole_conversation() -> None:
    messages: list[MessageRecord] = []
    for run in range(1, 7):
        messages.append(_record(run, "user", f"câu {run}"))
        answer = f"đáp {run} [Điều 999]"
        messages.append(_record(run, "assistant", answer, cited=(run,), found=(run, run + 100)))
    messages += [_record(7, "user", "cảm ơn nhé"), _record(7, "assistant", "Không có gì.")]
    recall = build_recall(messages)
    assert recall.questions == ("câu 3", "câu 4", "câu 5", "câu 6")
    assert recall.articles == (1, 101, 2, 102, 3, 103, 4, 104, 5, 105, 6, 106)
    assert recall.last_answer == "đáp 6 [Điều 999]"


async def test_the_articles_a_search_found_are_stored_with_the_answer() -> None:
    container, _ = await _container()
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    search = ToolCall("c1", "search_law", '{"query": "nghỉ phép"}')
    llm.queue((search,), "xong", "Theo [Điều 2].")
    service = chat_for(container)
    events = await ask(service, "nghỉ phép?")
    await service.wait_idle()
    conversation = next(getattr(e, "conversation_id", None) for e in events)
    assert conversation is not None
    stored = await container.repositories.conversations.messages(conversation)
    # The five searched; what they refer to is only named to the planner.
    assert len(stored[-1].article_ids) == 5 and stored[0].article_ids == ()


async def test_personal_data_of_an_earlier_turn_reaches_the_planner_masked() -> None:
    container, seen = await _container()
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    llm.queue("xong", "Gọi 0912345678 [Điều 2].", "xong", "Theo [Điều 2].")
    service = chat_for(container)
    first = await ask(service, "email tôi là an@example.com, nghỉ phép?")
    await service.wait_idle()
    conversation = next(getattr(e, "conversation_id", None) for e in first)
    await ask(service, "ví dụ đi", conversation_id=conversation)
    sent = seen.messages[-1][-1].content
    assert "Ngữ cảnh hội thoại" in sent and "[EMAIL" in sent and "[PHONE" in sent
    assert "an@example.com" not in sent and "0912345678" not in sent


@pytest.mark.parametrize("override", [{"agentic": False, "calc_tools": False}, {"planner": True}])
def test_the_context_needs_the_agentic_loop(override: dict[str, bool]) -> None:
    with pytest.raises(ValueError, match="followup_context"):
        build_container(
            Settings.model_validate({"followup_context": True, "agentic": True, **override})
        )
