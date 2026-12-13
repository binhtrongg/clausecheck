"""Conversations of one caller. Someone else's conversation is always 'not found'."""

import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.auth.subject import Subject
from app.conversation.errors import ConversationBusyError, ConversationNotFoundError
from app.conversation.history import History, build_recall, select_history
from app.conversation.policy import ConversationPolicy
from contract.models import (
    Citation,
    Conversation,
    ConversationList,
    ConversationSummary,
    Message,
    MessageAttachment,
)
from ports.clock import Clock
from ports.conversation_repository import (
    AttachmentRef,
    CitationRef,
    ConversationRecord,
    ConversationRepository,
    MessageRecord,
    MessageRole,
    MessageStatus,
)
from ports.feedback_repository import FeedbackRepository, Rating


@dataclass(frozen=True)
class Reply:
    """What the assistant said in a run, as it is stored."""

    text: str
    status: MessageStatus
    citations: tuple[CitationRef, ...]
    article_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class _Draft:
    role: MessageRole
    content: str
    status: MessageStatus
    citations: tuple[CitationRef, ...] = ()
    article_ids: tuple[int, ...] = ()
    attachments: tuple[AttachmentRef, ...] = ()


def _summary(record: ConversationRecord) -> ConversationSummary:
    return ConversationSummary(
        id=record.id,
        title=record.title,
        preview=record.preview,
        created_at=record.created_at,
        updated_at=record.updated_at,
        expires_at=record.expires_at,
    )


def _rating_of(record: MessageRecord, ratings: dict[str, Rating]) -> Rating | None:
    """Only the answer is rated; the question of the same run shares its run id."""
    return ratings.get(record.run_id) if record.role == "assistant" else None


def _attachment(ref: AttachmentRef, now: datetime) -> MessageAttachment:
    return MessageAttachment(
        id=ref.doc_id,
        name=ref.name,
        kind=ref.kind,
        size_bytes=ref.size_bytes,
        status="expired" if ref.expires_at <= now else "available",
    )


def _message(record: MessageRecord, rating: Rating | None, now: datetime) -> Message:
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
        feedback=rating,
        created_at=record.created_at,
        attachments=[_attachment(ref, now) for ref in record.attachments],
    )


class ConversationService:
    def __init__(
        self,
        repository: ConversationRepository,
        feedback: FeedbackRepository,
        clock: Clock,
        policy: ConversationPolicy,
    ) -> None:
        self._repository = repository
        self._feedback = feedback
        self._clock = clock
        self._retention = policy.retention
        self._history = policy.history
        self._lock_lease = policy.lock_lease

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
        ratings = await self._ratings(subject, messages)
        now = self._clock.now()
        return Conversation(
            id=record.id,
            title=record.title,
            preview=record.preview,
            created_at=record.created_at,
            updated_at=record.updated_at,
            expires_at=record.expires_at,
            running=self._is_running(record),
            messages=[_message(m, _rating_of(m, ratings), now) for m in messages],
        )

    async def _ratings(
        self, subject: Subject, messages: Sequence[MessageRecord]
    ) -> dict[str, Rating]:
        """The rating of each answered run, so a reopened conversation shows what was rated."""
        run_ids = sorted({m.run_id for m in messages if m.role == "assistant"})
        found = await asyncio.gather(*(self._feedback.get(run_id) for run_id in run_ids))
        return {f.run_id: f.value for f in found if f is not None and f.subject_id == subject.id}

    async def delete(self, subject: Subject, conversation_id: str) -> None:
        await self._owned(subject, conversation_id)
        if not await self._repository.delete(conversation_id, subject.id, self._clock.now()):
            raise ConversationBusyError(conversation_id)

    async def open_existing(
        self, subject: Subject, conversation_id: str, run_id: str
    ) -> tuple[ConversationRecord, History]:
        """Take the run lock and load the history; the caller must release it."""
        record = await self._owned(subject, conversation_id)
        now = self._clock.now()
        if not await self._repository.claim(record.id, run_id, now, now + self._lock_lease):
            raise ConversationBusyError(conversation_id)
        messages = await self._repository.messages(record.id)
        history = History(select_history(messages, self._history), build_recall(messages))
        return record, history

    async def rename(
        self, subject: Subject, conversation_id: str, title: str
    ) -> ConversationSummary:
        """The owner's title; from then on a generated one never replaces it."""
        if not await self._repository.rename(conversation_id, subject.id, title):
            raise ConversationNotFoundError(conversation_id)
        return _summary(await self._owned(subject, conversation_id))

    async def set_generated_title(self, conversation_id: str, title: str) -> bool:
        return await self._repository.set_generated_title(conversation_id, title)

    async def start_new(
        self, subject: Subject, question: str, run_id: str, title: str = ""
    ) -> ConversationRecord:
        now = self._clock.now()
        record = ConversationRecord(
            id=f"c_{uuid.uuid4().hex}",
            subject_id=subject.id,
            created_at=now,
            updated_at=now,
            expires_at=self._expiry(subject, now),
            preview=question[: self._history.preview_chars],
            title=title,
            active_run_id=run_id,
            locked_until=now + self._lock_lease,
        )
        await self._repository.create(record)
        return record

    async def add_question(
        self,
        subject: Subject,
        record: ConversationRecord,
        run_id: str,
        question: str,
        attachments: tuple[AttachmentRef, ...] = (),
    ) -> None:
        draft = _Draft("user", question, "complete", attachments=attachments)
        await self._add(subject, record, run_id, draft)

    async def add_reply(
        self, subject: Subject, record: ConversationRecord, run_id: str, reply: Reply
    ) -> None:
        draft = _Draft("assistant", reply.text, reply.status, reply.citations, reply.article_ids)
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
            article_ids=draft.article_ids,
            attachments=draft.attachments,
        )
        await self._repository.add_message(message, self._expiry(subject, now))

    async def delete_expired(self) -> int:
        return await self._repository.delete_expired(self._clock.now())

    async def release_all(self) -> None:
        """At startup no run can be in progress."""
        await self._repository.release_all()
