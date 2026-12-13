"""DocumentRepository port: the state of attachments. Reads are always scoped to the owner."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

DocumentStatus = Literal["pending", "ready", "failed"]
AttachmentKind = Literal["image", "pdf"]


@dataclass(frozen=True)
class DocumentRecord:
    doc_id: str
    user_id: str
    status: DocumentStatus
    sha256: str
    created_at: datetime
    expires_at: datetime
    pages: int | None = None
    # Pages read so far, for the progress of a pending document.
    pages_done: int = 0
    tokens: int | None = None
    error_code: str | None = None
    # Shown back to the owner only; never logged.
    filename: str = ""
    # Unknown (None) for documents made before these were kept.
    kind: AttachmentKind | None = None
    size_bytes: int | None = None


class DocumentRepository(Protocol):
    async def add(self, document: DocumentRecord) -> None: ...

    async def get(self, doc_id: str, user_id: str) -> DocumentRecord | None:
        """None for a missing document and for someone else's."""
        ...

    async def update(self, document: DocumentRecord) -> None:
        """Replace status, pages, pages_done, tokens and error code of an existing document."""
        ...

    async def fail_pending(self, error_code: str) -> int:
        """Mark every pending document failed, after a restart lost its task."""
        ...

    async def delete_expired(self, now: datetime) -> list[DocumentRecord]:
        """Delete expired documents and return them, to remove their files and vectors."""
        ...
