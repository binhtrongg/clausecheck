"""A conversation lock lapses by itself, so a run that vanished cannot block it for ever."""

import asyncio
import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from adapters.fakes.activity import InMemoryFeedbackRepository
from adapters.fakes.clock import FixedClock
from adapters.fakes.conversations import InMemoryConversationRepository
from app.auth.subject import Subject
from app.composition import build_container, chat_service
from app.config import Settings
from app.conversation.errors import ConversationBusyError
from app.conversation.policy import ConversationPolicy, HistoryPolicy, Retention
from app.conversation.service import ConversationService
from events.schema import ErrorEvent, RunStart
from tests.slice.support import CALLER, ask, build_pipeline, quota_service

LEASE = timedelta(minutes=5)
GUEST = Subject("g_1", "guest")


def _service(clock: FixedClock) -> ConversationService:
    retention = Retention(guest=timedelta(days=7), user=timedelta(days=30))
    policy = ConversationPolicy(retention, HistoryPolicy(10, 1000, 3.0, 80), LEASE)
    return ConversationService(
        InMemoryConversationRepository(), InMemoryFeedbackRepository(), clock, policy
    )


async def test_a_run_that_vanished_stops_blocking_when_its_lock_lapses() -> None:
    clock = FixedClock(datetime(2026, 12, 9, 8, tzinfo=UTC))
    service = _service(clock)
    record = await service.start_new(GUEST, "hỏi", "r_vanished")  # the run never finishes
    assert (await service.get(GUEST, record.id)).running is True
    with pytest.raises(ConversationBusyError):
        await service.open_existing(GUEST, record.id, "r_next")
    with pytest.raises(ConversationBusyError):
        await service.delete(GUEST, record.id)
    clock.advance(LEASE + timedelta(seconds=1))
    assert (await service.get(GUEST, record.id)).running is False
    await service.open_existing(GUEST, record.id, "r_next")  # taken over
    await service.release(record, "r_vanished")  # the old run waking up changes nothing
    assert (await service.get(GUEST, record.id)).running is True


async def test_a_client_that_leaves_before_the_stream_starts_does_not_block_for_ever() -> None:
    clock = FixedClock(datetime(2026, 12, 9, 8, tzinfo=UTC))
    conversations = _service(clock)
    container = dataclasses.replace(
        build_container(Settings()),
        pipeline=await build_pipeline(["Đúng [Điều 2].", "Đúng [Điều 2]."]),
        clock=clock,
    )
    service = chat_service(container, quota_service(), conversations, 30.0)
    first = await ask(service, "hỏi một")
    first_start = first[0]
    assert isinstance(first_start, RunStart) and first_start.conversation_id is not None
    conversation_id = first_start.conversation_id
    # Opened (lock taken) but the stream is never read: the client went away.
    await service.open("hỏi hai", CALLER, conversation_id)
    with pytest.raises(ConversationBusyError):
        await service.open("hỏi ba", CALLER, conversation_id)
    clock.advance(LEASE + timedelta(seconds=1))
    events = await ask(service, "hỏi ba", conversation_id=conversation_id)
    assert events[-1].type == "run_stop"


async def test_a_run_that_takes_too_long_is_stopped_before_its_lock_lapses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = dataclasses.replace(
        build_container(Settings()), pipeline=await build_pipeline(["unused"])
    )

    async def hang(*_: object) -> None:
        await asyncio.sleep(60)

    monkeypatch.setattr(container.pipeline, "run", hang)
    conversations = _service(FixedClock(datetime(2026, 12, 9, 8, tzinfo=UTC)))
    service = chat_service(container, quota_service(3), conversations, 0.05)
    events = await ask(service)
    error = events[-1]
    assert isinstance(error, ErrorEvent)
    assert (error.code, error.retryable) == ("upstream_error", True)
    start = events[0]
    assert isinstance(start, RunStart) and start.conversation_id is not None
    stored = await conversations.get(CALLER.subject, start.conversation_id)
    assert (stored.running, [m.status for m in stored.messages]) == (False, ["complete", "error"])
