"""A run is stored; the owner can list, read and delete it; nobody else can; it expires."""

import asyncio
import dataclasses
import logging
from datetime import UTC, datetime, timedelta

import pytest

from adapters.fakes.activity import InMemoryFeedbackRepository, InMemoryRunLog
from adapters.fakes.clock import FixedClock
from adapters.fakes.conversations import InMemoryConversationRepository
from adapters.fakes.llm import ScriptedLLM
from app.auth.subject import Subject
from app.chat.service import Caller
from app.composition import Container, build_container
from app.config import Settings
from app.conversation.cleanup import run_cleanup
from app.conversation.errors import ConversationBusyError, ConversationNotFoundError
from app.conversation.policy import ConversationPolicy, HistoryPolicy, Retention
from app.conversation.service import ConversationService, Reply
from events.schema import Event, RunStart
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

OTHER = Caller(Subject("g_other", "guest"), "198.51.100.9")
SECRET_QUESTION = "câu hỏi riêng tư về hợp đồng của tôi"


async def _container(*replies: str) -> Container:
    return dataclasses.replace(
        build_container(Settings()), pipeline=await build_pipeline(list(replies))
    )


def _started(events: list[Event]) -> RunStart:
    first = events[0]
    assert isinstance(first, RunStart)
    return first


async def test_a_run_stores_the_question_and_the_answer_with_citation_references() -> None:
    container = await _container("Đúng [Điều 2].")
    service = chat_for(container)
    events = await ask(service, SECRET_QUESTION)
    conversation_id = _started(events).conversation_id
    assert conversation_id is not None
    stored = await conversations_for(container).get(CALLER.subject, conversation_id)
    assert [(m.role, m.status, m.run_id) for m in stored.messages] == [
        ("user", "complete", events[0].run_id),
        ("assistant", "complete", events[0].run_id),
    ]
    assert stored.messages[0].content == SECRET_QUESTION
    assert [(c.article_no, c.clause_no) for c in stored.messages[1].citations] == [(2, None)]
    assert (stored.running, stored.preview) == (False, SECRET_QUESTION[:80])


async def test_a_second_question_sees_the_first_turn_as_history() -> None:
    container = await _container("Đáp một [Điều 2].", "Đáp hai [Điều 2].")
    service = chat_for(container)
    first = await ask(service, "hỏi một")
    await ask(service, "hỏi hai", conversation_id=_started(first).conversation_id)
    llm = container.pipeline._llm  # noqa: SLF001  # the scripted fake records what it was sent
    assert isinstance(llm, ScriptedLLM)
    sent = [(m.role, m.content) for m in llm.requests[1]][1:-1]
    assert sent == [("user", "hỏi một"), ("assistant", "Đáp một [Điều 2].")]


async def test_a_failed_run_is_stored_as_an_error_and_frees_the_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = await _container("unused")

    async def fail(*_: object) -> None:
        raise PortError("down")

    monkeypatch.setattr(container.pipeline, "run", fail)
    events = await ask(chat_for(container))
    stored = await conversations_for(container).get(
        CALLER.subject, str(_started(events).conversation_id)
    )
    assert [(m.role, m.status) for m in stored.messages] == [
        ("user", "complete"),
        ("assistant", "error"),
    ]
    assert stored.running is False


async def test_a_turned_away_new_conversation_is_not_stored() -> None:
    container = await _container("unused")
    events = await ask(chat_for(container, quota_service(0)))
    assert _started(events).conversation_id is None
    page = await conversations_for(container).list_for(CALLER.subject, 10, None)
    assert page.items == []


async def test_a_turned_away_question_leaves_an_existing_conversation_as_it_was() -> None:
    container = await _container("Đúng [Điều 2].")
    conversations = conversations_for(container)
    first = await ask(chat_for(container, quota_service(1)), "hỏi một")
    conversation_id = str(_started(first).conversation_id)
    again = await ask(
        chat_for(container, quota_service(0)), "hỏi hai", conversation_id=conversation_id
    )
    assert _started(again).conversation_id == conversation_id
    stored = await conversations.get(CALLER.subject, conversation_id)
    assert len(stored.messages) == 2 and stored.running is False


async def test_a_cancelled_run_is_stored_as_cancelled_and_frees_the_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
    stream = await open_stream(chat_for(container))
    conversation_id = str(_started([await anext(stream)]).conversation_id)
    await started.wait()
    await stream.aclose()
    conversations = conversations_for(container)
    async with asyncio.timeout(1):
        await recorded.wait()
    stored = await conversations.get(CALLER.subject, conversation_id)
    assert [m.status for m in stored.messages] == ["complete", "cancelled"]


async def test_a_conversation_with_a_run_in_progress_is_busy_for_chat_and_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = await _container("unused")
    release = asyncio.Event()
    started = asyncio.Event()

    async def slow(*_: object) -> None:
        started.set()
        await release.wait()
        raise PortError("done")

    monkeypatch.setattr(container.pipeline, "run", slow)
    service = chat_for(container)
    stream = await open_stream(service)
    conversation_id = str(_started([await anext(stream)]).conversation_id)
    await started.wait()
    with pytest.raises(ConversationBusyError):
        await service.open("hỏi tiếp", CALLER, conversation_id)
    with pytest.raises(ConversationBusyError):
        await conversations_for(container).delete(CALLER.subject, conversation_id)
    assert (await conversations_for(container).get(CALLER.subject, conversation_id)).running
    release.set()
    [event async for event in stream]
    await conversations_for(container).delete(CALLER.subject, conversation_id)


async def test_someone_elses_conversation_is_not_found_for_every_operation() -> None:
    container = await _container("Đúng [Điều 2].")
    service = chat_for(container)
    conversation_id = str(_started(await ask(service)).conversation_id)
    conversations = conversations_for(container)
    with pytest.raises(ConversationNotFoundError):
        await conversations.get(OTHER.subject, conversation_id)
    with pytest.raises(ConversationNotFoundError):
        await conversations.delete(OTHER.subject, conversation_id)
    with pytest.raises(ConversationNotFoundError):
        await service.open("hỏi", OTHER, conversation_id)
    assert (await conversations.list_for(OTHER.subject, 10, None)).items == []
    assert (await conversations.get(CALLER.subject, conversation_id)).id == conversation_id


def _expiring(clock: FixedClock) -> ConversationService:
    retention = Retention(guest=timedelta(days=7), user=timedelta(days=30))
    history = HistoryPolicy(10, 1000, 3.0, 80)
    lease = timedelta(minutes=5)
    policy = ConversationPolicy(retention, history, lease)
    return ConversationService(
        InMemoryConversationRepository(), InMemoryFeedbackRepository(), clock, policy
    )


async def test_guest_conversations_expire_7_days_after_the_last_activity_and_users_after_30() -> (
    None
):
    clock = FixedClock(datetime(2026, 12, 1, tzinfo=UTC))
    service = _expiring(clock)
    guest, user = Subject("g_1", "guest"), Subject("u_1", "user")
    kept = {}
    for subject in (guest, user):
        record = await service.start_new(subject, "hỏi", "r1")
        await service.add_question(subject, record, "r1", "hỏi")
        await service.release(record, "r1")
        kept[subject.id] = record
    clock.advance(timedelta(days=6))
    assert await service.delete_expired() == 0
    # Activity moves the guest's expiry another 7 days from now.
    await service.open_existing(guest, kept["g_1"].id, "r2")
    await service.add_reply(guest, kept["g_1"], "r2", Reply("đáp", "complete", ()))
    await service.release(kept["g_1"], "r2")
    clock.advance(timedelta(days=6, hours=23))
    assert await service.delete_expired() == 0
    clock.advance(timedelta(hours=2))
    assert await service.delete_expired() == 1  # the guest conversation, 7 days after its reply
    with pytest.raises(ConversationNotFoundError):
        await service.get(guest, kept["g_1"].id)
    assert (await service.get(user, kept["u_1"].id)).id == kept["u_1"].id
    clock.advance(timedelta(days=24))
    assert await service.delete_expired() == 1


async def test_the_cleanup_task_removes_expired_conversations_and_survives_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = FixedClock(datetime(2026, 12, 1, tzinfo=UTC))
    service = _expiring(clock)
    guest = Subject("g_1", "guest")
    record = await service.start_new(guest, "hỏi", "r1")
    await service.release(record, "r1")
    clock.advance(timedelta(days=8))
    real = service.delete_expired
    calls = 0
    third_round = asyncio.Event()

    async def flaky() -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise PortError("database is down")
        removed = await real()
        if calls >= 3:
            third_round.set()
        return removed

    monkeypatch.setattr(service, "delete_expired", flaky)
    task = asyncio.create_task(run_cleanup(service, 0.01))
    async with asyncio.timeout(2):
        await third_round.wait()
    task.cancel()
    with pytest.raises(ConversationNotFoundError):
        await service.get(guest, record.id)


async def test_no_conversation_text_reaches_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    container = await _container("Đúng [Điều 2].")
    await ask(chat_for(container), SECRET_QUESTION)
    assert SECRET_QUESTION not in caplog.text
