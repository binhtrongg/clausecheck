"""The answer reaches the user while it is written; what cannot be taken back is marked."""

import asyncio
import dataclasses

import pytest

from adapters.fakes.llm import ScriptedLLM, StreamScript
from adapters.rule_guard.guard import GuardSettings, RuleInputGuard
from agent.answer import AnswerPipeline
from agent.draft import UNCITED_NOTE
from app.composition import Container, build_container
from app.config import Settings
from events.schema import (
    BlockDelta,
    BlockStart,
    CitationBlock,
    ErrorEvent,
    Event,
    RunStart,
    TextDelta,
)
from ports.errors import PortError
from ports.run_log import RunRecord
from tests.slice.support import (
    CALLER,
    ask,
    build_pipeline,
    chat_for,
    conversations_for,
    open_stream,
    quota_service,
)

PHONE_QUESTION = "Số tôi là 0912345678, thử việc bao lâu?"


async def container_for(llm: ScriptedLLM, *, guard: bool = False) -> Container:
    base = await build_pipeline([])
    plain = build_container(Settings(input_guard=False, pii_masking=False))
    return dataclasses.replace(
        plain,
        pipeline=AnswerPipeline(base.retriever, llm, top_k=2, stream=True),
        input_guard=RuleInputGuard(GuardSettings(True, True, 4000, 160)) if guard else None,
    )


def deltas(events: list[Event]) -> list[str]:
    return [
        e.delta.text for e in events if isinstance(e, BlockDelta) and isinstance(e.delta, TextDelta)
    ]


def conversation_id_of(events: list[Event]) -> str:
    start = events[0]
    assert isinstance(start, RunStart) and start.conversation_id
    return start.conversation_id


def cited(events: list[Event]) -> list[int]:
    return [
        e.block.article_no
        for e in events
        if isinstance(e, BlockStart) and isinstance(e.block, CitationBlock)
    ]


def assert_well_formed(events: list[Event]) -> None:
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    types = [e.type for e in events]
    assert types.count("block_start") == types.count("block_stop")


async def test_the_text_comes_in_pieces_and_the_event_order_is_kept() -> None:
    llm = ScriptedLLM(["Thử việc tối đa 60 ngày theo [Điều 2]."])
    events = await ask(chat_for(await container_for(llm)), "hỏi")
    assert_well_formed(events)
    assert len(deltas(events)) > 3
    assert "".join(deltas(events)) == "Thử việc tối đa 60 ngày theo [Điều 2]."
    types = [e.type for e in events]
    assert (types[0], types[-1]) == ("run_start", "run_stop")
    text_stop = max(i for i, e in enumerate(events) if e.type == "block_stop")
    first_citation = next(
        i
        for i, e in enumerate(events)
        if isinstance(e, BlockStart) and isinstance(e.block, CitationBlock)
    )
    last_delta = max(i for i, e in enumerate(events) if isinstance(e, BlockDelta))
    assert last_delta < first_citation < text_stop + 1
    assert cited(events) == [2]
    assert len(llm.requests) == 1


async def test_a_placeholder_cut_in_two_is_restored_before_it_is_shown() -> None:
    script = StreamScript(("Đã ghi nhận số [PHO", "NE_1] của bạn [Điều ", "2]."))
    container = await container_for(ScriptedLLM([script]), guard=True)
    service = chat_for(container)
    events = await ask(service, PHONE_QUESTION)
    shown = deltas(events)
    assert "".join(shown) == "Đã ghi nhận số 0912345678 của bạn [Điều 2]."
    assert not any("[PHO" in piece or "NE_1" in piece for piece in shown)
    assert_well_formed(events)
    stored = await conversations_for(container).get(CALLER.subject, conversation_id_of(events))
    assert stored.messages[1].content == "".join(shown)


async def test_a_bracket_that_is_not_a_placeholder_is_not_held_back() -> None:
    script = StreamScript(("Xem [Điều ", "2] và [", "ghi chú"))
    events = await ask(chat_for(await container_for(ScriptedLLM([script]))), "hỏi")
    assert deltas(events)[0] == "Xem [Điều "
    assert "".join(deltas(events)).startswith("Xem [Điều 2] và [ghi chú")


async def test_an_article_outside_the_retrieved_context_gets_no_citation_block() -> None:
    llm = ScriptedLLM(["Theo [Điều 99] và [Điều 2] thì được."])
    events = await ask(chat_for(await container_for(llm)), "hỏi")
    assert cited(events) == [2]
    text = "".join(deltas(events))
    assert "Điều 99 được nhắc" in text and "chưa được xác minh" in text
    assert events[-1].type == "run_stop"


async def test_an_answer_without_any_valid_citation_is_marked_not_replaced() -> None:
    llm = ScriptedLLM(["Cứ làm thế nào cũng được.", "không dùng đến"])
    events = await ask(chat_for(await container_for(llm)), "hỏi")
    text = "".join(deltas(events))
    assert text.startswith("Cứ làm thế nào cũng được.") and text.endswith(UNCITED_NOTE)
    assert cited(events) == [] and len(llm.requests) == 1
    assert events[-1].type == "run_stop"


async def test_a_failure_halfway_closes_the_block_and_stores_a_partial_message() -> None:
    script = StreamScript(("Thử việc tối đa ", "60 ngày [Điều"), error=PortError("cut"))
    container = await container_for(ScriptedLLM([script]))
    quota = quota_service(5)
    events = await ask(chat_for(container, quota), "hỏi")
    assert_well_formed(events)
    assert "".join(deltas(events)) == "Thử việc tối đa 60 ngày [Điều"
    last = events[-1]
    assert isinstance(last, ErrorEvent) and last.code == "upstream_error"
    assert "run_stop" not in [e.type for e in events]
    assert cited(events) == []
    stored = await conversations_for(container).get(CALLER.subject, conversation_id_of(events))
    assert [m.status for m in stored.messages] == ["complete", "partial"]
    assert stored.messages[1].content == "Thử việc tối đa 60 ngày [Điều"


async def test_the_held_end_is_shown_when_the_stream_breaks() -> None:
    script = StreamScript(("Số [PHO",), error=PortError("cut"))
    events = await ask(
        chat_for(await container_for(ScriptedLLM([script]), guard=True)), PHONE_QUESTION
    )
    assert "".join(deltas(events)) == "Số [PHO"
    assert_well_formed(events)


async def test_a_run_cancelled_halfway_is_stored_as_cancelled_with_what_was_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = StreamScript(("Thử việc tối đa ", "60 ngày"), hold=asyncio.Event())
    container = await container_for(ScriptedLLM([script]))
    run_log = container.repositories.run_log
    recorded = asyncio.Event()
    record = run_log.record

    async def record_and_signal(run: RunRecord) -> None:
        await record(run)
        if run.status != "running":  # the first record is the start of the run
            recorded.set()

    monkeypatch.setattr(run_log, "record", record_and_signal)
    stream = await open_stream(chat_for(container))
    seen: list[Event] = []
    async for event in stream:
        seen.append(event)
        if len(deltas(seen)) == 2:
            break
    await stream.aclose()
    conversations = conversations_for(container)
    conversation_id = conversation_id_of(seen)
    async with asyncio.timeout(2):
        await recorded.wait()
    stored = await conversations.get(CALLER.subject, conversation_id)
    assert [m.status for m in stored.messages] == ["complete", "cancelled"]
    assert stored.messages[1].content == "Thử việc tối đa 60 ngày"


def test_streaming_is_on_by_default_and_needs_a_client_that_can_stream() -> None:
    assert Settings().streaming is True
    assert build_container(Settings()).pipeline._stream is True  # noqa: SLF001
    with pytest.raises(ValueError, match="stream"):
        AnswerPipeline(object(), object(), top_k=1, stream=True)  # type: ignore[arg-type]  # a client that cannot stream
