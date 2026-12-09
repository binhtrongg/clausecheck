"""In-memory attachment states."""

from dataclasses import replace
from datetime import datetime

from ports.document_repository import DocumentRecord


class InMemoryDocumentRepository:
    def __init__(self) -> None:
        self._documents: dict[str, DocumentRecord] = {}

    async def add(self, document: DocumentRecord) -> None:
        self._documents[document.doc_id] = document

    async def get(self, doc_id: str, user_id: str) -> DocumentRecord | None:
        document = self._documents.get(doc_id)
        return document if document and document.user_id == user_id else None

    async def update(self, document: DocumentRecord) -> None:
        stored = self._documents[document.doc_id]
        self._documents[document.doc_id] = replace(
            stored,
            status=document.status,
            pages=document.pages,
            pages_done=document.pages_done,
            tokens=document.tokens,
            error_code=document.error_code,
        )

    async def fail_pending(self, error_code: str) -> int:
        pending = [d for d in self._documents.values() if d.status == "pending"]
        for document in pending:
            self._documents[document.doc_id] = replace(
                document, status="failed", error_code=error_code
            )
        return len(pending)

    async def delete_expired(self, now: datetime) -> list[DocumentRecord]:
        expired = [d for d in self._documents.values() if d.expires_at <= now]
        for document in expired:
            del self._documents[document.doc_id]
        return expired
