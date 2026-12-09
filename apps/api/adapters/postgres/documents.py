"""Attachment states in Postgres."""

from datetime import datetime
from typing import get_args

from sqlalchemy import delete, select, update

from adapters.postgres.engine import Sessions
from adapters.postgres.models import DocumentRow
from adapters.postgres.values import literal
from ports.document_repository import DocumentRecord, DocumentStatus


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
            tokens=document.tokens,
            sha256=document.sha256,
            created_at=document.created_at,
            expires_at=document.expires_at,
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
        return DocumentRecord(
            doc_id=row.doc_id,
            user_id=row.user_id,
            status=literal(row.status, get_args(DocumentStatus)),
            sha256=row.sha256,
            created_at=row.created_at,
            expires_at=row.expires_at,
            pages=row.pages,
            tokens=row.tokens,
            error_code=row.error_code,
        )

    async def update(self, document: DocumentRecord) -> None:
        statement = (
            update(DocumentRow)
            .where(DocumentRow.doc_id == document.doc_id)
            .values(
                status=document.status,
                pages=document.pages,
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

    async def delete_expired(self, now: datetime) -> list[str]:
        statement = (
            delete(DocumentRow).where(DocumentRow.expires_at <= now).returning(DocumentRow.doc_id)
        )
        async with self._sessions.begin() as session:
            return list((await session.execute(statement)).scalars())
