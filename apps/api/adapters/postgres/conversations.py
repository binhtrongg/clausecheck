"""Conversations in Postgres."""

from collections.abc import Sequence
from datetime import datetime
from typing import get_args

from pydantic import TypeAdapter
from sqlalchemy import ColumnElement, delete, or_, select, tuple_, update

from adapters.postgres.engine import Sessions
from adapters.postgres.models import ConversationRow, MessageRow
from adapters.postgres.values import literal
from ports.conversation_repository import (
    AttachmentRef,
    CitationRef,
    ConversationPage,
    ConversationRecord,
    InvalidCursorError,
    MessageRecord,
    MessageRole,
    MessageStatus,
)

_CITATIONS = TypeAdapter(tuple[CitationRef, ...])
_ATTACHMENTS = TypeAdapter(tuple[AttachmentRef, ...])


def _conversation(row: ConversationRow) -> ConversationRecord:
    return ConversationRecord(
        id=row.id,
        subject_id=row.subject_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        expires_at=row.expires_at,
        preview=row.preview,
        title=row.title,
        title_locked=row.title_locked,
        active_run_id=row.active_run_id,
        locked_until=row.locked_until,
    )


def _message(row: MessageRow) -> MessageRecord:
    return MessageRecord(
        id=row.id,
        conversation_id=row.conversation_id,
        run_id=row.run_id,
        role=literal(row.role, get_args(MessageRole)),
        content=row.content,
        status=literal(row.status, get_args(MessageStatus)),
        created_at=row.created_at,
        citations=_CITATIONS.validate_python(row.citations),
        article_ids=tuple(row.article_ids),
        attachments=_ATTACHMENTS.validate_python(row.attachments),
    )


def _free(now: datetime) -> ColumnElement[bool]:
    """No run holds the conversation, or the hold has lapsed."""
    return or_(ConversationRow.active_run_id.is_(None), ConversationRow.locked_until <= now)


class PostgresConversationRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def create(self, conversation: ConversationRecord) -> None:
        row = ConversationRow(
            id=conversation.id,
            subject_id=conversation.subject_id,
            active_run_id=conversation.active_run_id,
            locked_until=conversation.locked_until,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            expires_at=conversation.expires_at,
            preview=conversation.preview,
            title=conversation.title,
            title_locked=conversation.title_locked,
        )
        async with self._sessions.begin() as session:
            session.add(row)

    async def get(self, conversation_id: str, subject_id: str) -> ConversationRecord | None:
        query = select(ConversationRow).where(
            ConversationRow.id == conversation_id, ConversationRow.subject_id == subject_id
        )
        async with self._sessions() as session:
            row = (await session.execute(query)).scalar_one_or_none()
            return _conversation(row) if row else None

    async def list_for(
        self, subject_id: str, limit: int, cursor: str | None = None
    ) -> ConversationPage:
        order = (ConversationRow.updated_at, ConversationRow.id)
        query = select(ConversationRow).where(ConversationRow.subject_id == subject_id)
        if cursor is not None:
            after = await self.get(cursor, subject_id)
            if after is None:
                raise InvalidCursorError("unknown cursor")
            query = query.where(tuple_(*order) < tuple_(after.updated_at, after.id))
        # One extra row tells whether there is a next page.
        query = query.order_by(*(column.desc() for column in order)).limit(limit + 1)
        async with self._sessions() as session:
            rows = list((await session.execute(query)).scalars())
        page = tuple(_conversation(row) for row in rows[:limit])
        return ConversationPage(page, page[-1].id if len(rows) > limit else None)

    async def add_message(self, message: MessageRecord, expires_at: datetime) -> None:
        row = MessageRow(
            id=message.id,
            conversation_id=message.conversation_id,
            run_id=message.run_id,
            role=message.role,
            content=message.content,
            status=message.status,
            citations=_CITATIONS.dump_python(message.citations, mode="json"),
            article_ids=list(message.article_ids),
            attachments=_ATTACHMENTS.dump_python(message.attachments, mode="json"),
            created_at=message.created_at,
        )
        touched = (
            update(ConversationRow)
            .where(ConversationRow.id == message.conversation_id)
            .values(updated_at=message.created_at, expires_at=expires_at)
        )
        async with self._sessions.begin() as session:
            session.add(row)
            await session.execute(touched)

    async def messages(self, conversation_id: str) -> Sequence[MessageRecord]:
        query = (
            select(MessageRow)
            .where(MessageRow.conversation_id == conversation_id)
            .order_by(MessageRow.position)
        )
        async with self._sessions() as session:
            return [_message(row) for row in (await session.execute(query)).scalars()]

    async def claim(
        self, conversation_id: str, run_id: str, now: datetime, until: datetime
    ) -> bool:
        statement = (
            update(ConversationRow)
            .where(ConversationRow.id == conversation_id, _free(now))
            .values(active_run_id=run_id, locked_until=until)
            .returning(ConversationRow.id)
        )
        async with self._sessions.begin() as session:
            return (await session.execute(statement)).first() is not None

    async def set_generated_title(self, conversation_id: str, title: str) -> bool:
        # The lock is checked in the statement itself, so a rename in between cannot be lost.
        statement = (
            update(ConversationRow)
            .where(ConversationRow.id == conversation_id, ConversationRow.title_locked.is_(False))
            .values(title=title)
            .returning(ConversationRow.id)
        )
        async with self._sessions.begin() as session:
            return (await session.execute(statement)).first() is not None

    async def rename(self, conversation_id: str, subject_id: str, title: str) -> bool:
        statement = (
            update(ConversationRow)
            .where(ConversationRow.id == conversation_id, ConversationRow.subject_id == subject_id)
            .values(title=title, title_locked=True)
            .returning(ConversationRow.id)
        )
        async with self._sessions.begin() as session:
            return (await session.execute(statement)).first() is not None

    async def release(self, conversation_id: str, run_id: str) -> None:
        statement = (
            update(ConversationRow)
            .where(ConversationRow.id == conversation_id, ConversationRow.active_run_id == run_id)
            .values(active_run_id=None, locked_until=None)
        )
        async with self._sessions.begin() as session:
            await session.execute(statement)

    async def release_all(self) -> None:
        async with self._sessions.begin() as session:
            await session.execute(
                update(ConversationRow).values(active_run_id=None, locked_until=None)
            )

    async def delete(self, conversation_id: str, subject_id: str, now: datetime) -> bool:
        statement = (
            delete(ConversationRow)
            .where(
                ConversationRow.id == conversation_id,
                ConversationRow.subject_id == subject_id,
                _free(now),
            )
            .returning(ConversationRow.id)
        )
        async with self._sessions.begin() as session:
            return (await session.execute(statement)).first() is not None

    async def delete_expired(self, now: datetime) -> int:
        statement = (
            delete(ConversationRow)
            .where(ConversationRow.expires_at <= now)
            .returning(ConversationRow.id)
        )
        async with self._sessions.begin() as session:
            return len((await session.execute(statement)).all())
