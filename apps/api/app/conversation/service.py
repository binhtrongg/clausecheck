"""Conversations of one caller. Someone else's conversation is always 'not found'."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.auth.subject import Subject
from app.conversation.errors import ConversationBusyError, ConversationNotFoundError
from app.conversation.history import select_history
from app.conversation.policy import HistoryPolicy, Retention
from contract.models import (
    Citation,
    Conversation,
    ConversationList,
    ConversationSummary,
    Message,
)
from ports.clock import Clock
from ports.conversation_repository import (
    CitationRef,
    ConversationRecord,
    ConversationRepository,
    MessageRecord,
    MessageRole,
    MessageStatus,
)
from ports.llm_client import ChatMessage


@dataclass(frozen=True)
class Reply:
    """What the assistant said in a run, as it is stored."""

    text: str
    status: MessageStatus
    citations: tuple[CitationRef, ...]


@dataclass(frozen=True)
class _Draft:
    role: MessageRole
    content: str
    status: MessageStatus
    citations: tuple[CitationRef, ...] = ()


def _summary(record: ConversationRecord) -> ConversationSummary:
    return ConversationSummary(
        id=record.id,
        preview=record.preview,
        created_at=record.created_at,
        updated_at=record.updated_at,
        expires_at=record.expires_at,
    )


def _message(record: MessageRecord) -> Message:
    citations = [
        Citation(law_id=ref.law_id, article_no=ref.article_no, clause_no=ref.clause_no)
        for ref in record.citations
    ]
    return Message(
        id=record.id,
        run_id=record.run_id,
        role=record.role,
        content=record.content,
        status=record.status,
        citations=citations,
        created_at=record.created_at,
    )


class ConversationService:
    def __init__(
        self,
        repository: ConversationRepository,
        clock: Clock,
        retention: Retention,
        history: HistoryPolicy,
        lock_lease: timedelta,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._retention = retention
        self._history = history
        # How long a run may hold a conversation: its deadline plus a margin.
        self._lock_lease = lock_lease

    def _expiry(self, subject: Subject, now: datetime) -> datetime:
        keep: timedelta = self._retention.user if subject.kind == "user" else self._retention.guest
        return now + keep

    def _is_running(self, record: ConversationRecord) -> bool:
        lapsed = record.locked_until is None or record.locked_until <= self._clock.now()
        return record.active_run_id is not None and not lapsed

    async def _owned(self, subject: Subject, conversation_id: str) -> ConversationRecord:
        record = await self._repository.get(conversation_id, subject.id)
        if record is None:
            raise ConversationNotFoundError(conversation_id)
        return record

    async def list_for(self, subject: Subject, limit: int, cursor: str | None) -> ConversationList:
        page = await self._repository.list_for(subject.id, limit, cursor)
        return ConversationList(
            items=[_summary(record) for record in page.items], next_cursor=page.next_cursor
        )

    async def get(self, subject: Subject, conversation_id: str) -> Conversation:
        record = await self._owned(subject, conversation_id)
        messages = await self._repository.messages(record.id)
        return Conversation(
            id=record.id,
            preview=record.preview,
            created_at=record.created_at,
            updated_at=record.updated_at,
            expires_at=record.expires_at,
            running=self._is_running(record),
            messages=[_message(m) for m in messages],
        )

    async def delete(self, subject: Subject, conversation_id: str) -> None:
        await self._owned(subject, conversation_id)
        if not await self._repository.delete(conversation_id, subject.id, self._clock.now()):
            raise ConversationBusyError(conversation_id)

    async def open_existing(
        self, subject: Subject, conversation_id: str, run_id: str
    ) -> tuple[ConversationRecord, tuple[ChatMessage, ...]]:
        """Take the run lock and load the history; the caller must release it."""
        record = await self._owned(subject, conversation_id)
        now = self._clock.now()
        if not await self._repository.claim(record.id, run_id, now, now + self._lock_lease):
            raise ConversationBusyError(conversation_id)
        history = select_history(await self._repository.messages(record.id), self._history)
        return record, history

    async def start_new(self, subject: Subject, question: str, run_id: str) -> ConversationRecord:
        now = self._clock.now()
        record = ConversationRecord(
            id=f"c_{uuid.uuid4().hex}",
            subject_id=subject.id,
            created_at=now,
            updated_at=now,
            expires_at=self._expiry(subject, now),
            preview=question[: self._history.preview_chars],
            active_run_id=run_id,
            locked_until=now + self._lock_lease,
        )
        await self._repository.create(record)
        return record

    async def add_question(
        self, subject: Subject, record: ConversationRecord, run_id: str, question: str
    ) -> None:
        await self._add(subject, record, run_id, _Draft("user", question, "complete"))

    async def add_reply(
        self, subject: Subject, record: ConversationRecord, run_id: str, reply: Reply
    ) -> None:
        draft = _Draft("assistant", reply.text, reply.status, reply.citations)
        await self._add(subject, record, run_id, draft)

    async def release(self, record: ConversationRecord, run_id: str) -> None:
        await self._repository.release(record.id, run_id)

    async def _add(
        self, subject: Subject, record: ConversationRecord, run_id: str, draft: _Draft
    ) -> None:
        now = self._clock.now()
        message = MessageRecord(
            id=f"m_{uuid.uuid4().hex}",
            conversation_id=record.id,
            run_id=run_id,
            role=draft.role,
            content=draft.content,
            status=draft.status,
            created_at=now,
            citations=draft.citations,
        )
        await self._repository.add_message(message, self._expiry(subject, now))

    async def delete_expired(self) -> int:
        return await self._repository.delete_expired(self._clock.now())

    async def release_all(self) -> None:
        """At startup no run can be in progress."""
        await self._repository.release_all()
