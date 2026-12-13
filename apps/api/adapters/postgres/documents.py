"""Attachment states in Postgres."""

from datetime import datetime
from typing import get_args

from sqlalchemy import delete, select, update

from adapters.postgres.engine import Sessions
from adapters.postgres.models import DocumentRow
from adapters.postgres.values import literal
from ports.document_repository import AttachmentKind, DocumentRecord, DocumentStatus


def _record(row: DocumentRow) -> DocumentRecord:
    return DocumentRecord(
        doc_id=row.doc_id,
        user_id=row.user_id,
        status=literal(row.status, get_args(DocumentStatus)),
        sha256=row.sha256,
        created_at=row.created_at,
        expires_at=row.expires_at,
        pages=row.pages,
        pages_done=row.pages_done,
        tokens=row.tokens,
        error_code=row.error_code,
        filename=row.filename,
        kind=None if row.kind is None else literal(row.kind, get_args(AttachmentKind)),
        size_bytes=row.size_bytes,
    )


class PostgresDocumentRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def add(self, document: DocumentRecord) -> None:
        row = DocumentRow(
            doc_id=document.doc_id,
            user_id=document.user_id,
            status=document.status,
            error_code=document.error_code,
            pages=document.pages,
            pages_done=document.pages_done,
            tokens=document.tokens,
            sha256=document.sha256,
            created_at=document.created_at,
            expires_at=document.expires_at,
            filename=document.filename,
            kind=document.kind,
            size_bytes=document.size_bytes,
        )
        async with self._sessions.begin() as session:
            session.add(row)

    async def get(self, doc_id: str, user_id: str) -> DocumentRecord | None:
        query = select(DocumentRow).where(
            DocumentRow.doc_id == doc_id, DocumentRow.user_id == user_id
        )
        async with self._sessions() as session:
            row = (await session.execute(query)).scalar_one_or_none()
        if row is None:
            return None
        return _record(row)

    async def update(self, document: DocumentRecord) -> None:
        statement = (
            update(DocumentRow)
            .where(DocumentRow.doc_id == document.doc_id)
            .values(
                status=document.status,
                pages=document.pages,
                pages_done=document.pages_done,
                tokens=document.tokens,
                error_code=document.error_code,
            )
        )
        async with self._sessions.begin() as session:
            await session.execute(statement)

    async def fail_pending(self, error_code: str) -> int:
        statement = (
            update(DocumentRow)
            .where(DocumentRow.status == "pending")
            .values(status="failed", error_code=error_code)
            .returning(DocumentRow.doc_id)
        )
        async with self._sessions.begin() as session:
            return len((await session.execute(statement)).all())

    async def delete_expired(self, now: datetime) -> list[DocumentRecord]:
        statement = delete(DocumentRow).where(DocumentRow.expires_at <= now).returning(DocumentRow)
        async with self._sessions.begin() as session:
            return [_record(row) for row in (await session.execute(statement)).scalars()]
