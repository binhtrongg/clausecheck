"""Accept an upload, read it in the background, answer for its status, hand its text to chat."""

import asyncio
import hashlib
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.auth.subject import Subject
from app.http.errors import ApiError
from app.quota.service import QuotaService
from app.upload.errors import (
    ATTACHMENTS_TOO_LARGE_MESSAGE,
    AttachmentsTooLargeError,
    DocumentNotFoundError,
    DocumentNotReadyError,
)
from app.upload.ingest import Ingestor
from contract.models import DocErrorCode, Document
from ingestion.attachments.inspect import FileKind, RejectedFileError, UploadLimits, inspect_file
from ingestion.attachments.names import clean_filename
from ingestion.attachments.stored import delete_document, load_pages, original_key, text_key
from ports.clock import Clock
from ports.document_repository import AttachmentKind, DocumentRecord, DocumentRepository
from ports.file_store import FileStore, FileStoreError
from ports.vision_ocr import PageText

logger = logging.getLogger(__name__)

HTTP_UNAUTHORIZED = 401
HTTP_TOO_LARGE = 413
HTTP_UNSUPPORTED = 415
HTTP_TOO_MANY = 429
HTTP_UNAVAILABLE = 503


@dataclass(frozen=True)
class Attachment:
    """A ready document's text, for the chat. Untrusted data, never instructions."""

    doc_id: str
    filename: str
    pages: tuple[PageText, ...]
    tokens: int
    # What a message keeps about the file (never its content), for the attachment list.
    kind: AttachmentKind | None
    size_bytes: int | None
    expires_at: datetime


_KIND_NAMES: dict[FileKind, AttachmentKind] = {
    FileKind.PDF: "pdf",
    FileKind.PNG: "image",
    FileKind.JPEG: "image",
}


def _view(record: DocumentRecord) -> Document:
    return Document(
        doc_id=record.doc_id,
        filename=record.filename,
        status=record.status,
        pages=record.pages,
        pages_done=record.pages_done,
        error_code=_doc_error(record.error_code),
        expires_at=record.expires_at,
    )


def _doc_error(code: str | None) -> DocErrorCode | None:
    match code:
        case None:
            return None
        case "unsupported_file" | "input_blocked" | "ocr_failed" | "internal_error":
            return code
        case _:
            return "internal_error"


def _seconds_to_next_day(now: datetime) -> int:
    tomorrow = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), UTC)
    return max(1, int((tomorrow - now).total_seconds()))


class UploadService:
    def __init__(
        self,
        documents: DocumentRepository,
        files: FileStore,
        quota: QuotaService,
        ingestor: Ingestor,
        clock: Clock,
        limits: UploadLimits,
        ttl: timedelta,
        direct_max_tokens: int,
    ) -> None:
        self._direct_max_tokens = direct_max_tokens
        self._documents = documents
        self._files = files
        self._quota = quota
        self._ingestor = ingestor
        self._clock = clock
        self._limits = limits
        self._ttl = ttl
        # Keeps the background reads alive until they end.
        self._tasks: set[asyncio.Task[None]] = set()

    @staticmethod
    def _require_user(subject: Subject) -> None:
        """Attachments belong to signed-in users; the contract answers a guest with 401."""
        if subject.kind != "user":
            raise ApiError(HTTP_UNAUTHORIZED, "unauthorized")

    async def accept(self, subject: Subject, address: str, name: str, data: bytes) -> Document:
        self._require_user(subject)
        try:
            info = inspect_file(data, self._limits)
        except RejectedFileError as exc:
            if exc.too_large:
                raise ApiError(HTTP_TOO_LARGE, "payload_too_large") from exc
            raise ApiError(HTTP_UNSUPPORTED, "unsupported_file") from exc
        ticket = await self._quota.consume(subject, address, "uploads")
        if ticket is None:
            now = self._clock.now()
            raise ApiError(HTTP_TOO_MANY, "quota_exceeded", _seconds_to_next_day(now))
        now = self._clock.now()
        record = DocumentRecord(
            doc_id=f"d_{uuid.uuid4().hex}",
            user_id=subject.id,
            status="pending",
            sha256=hashlib.sha256(data).hexdigest(),
            created_at=now,
            expires_at=now + self._ttl,
            pages=info.pages,
            filename=clean_filename(name),
            kind=_KIND_NAMES[info.kind],
            size_bytes=len(data),
        )
        try:
            await self._store(record, data)
        except Exception:
            await self._quota.refund(ticket)
            raise
        task = asyncio.create_task(self._ingestor.run(record, info.kind))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return _view(record)

    async def _store(self, record: DocumentRecord, data: bytes) -> None:
        """Keep the original and register it; if either step fails, nothing stays behind."""
        key = original_key(record.user_id, record.doc_id)
        try:
            await self._files.put(key, data)
        except FileStoreError as exc:
            logger.error("document %s: file store failed: %s", record.doc_id, type(exc).__name__)
            raise ApiError(HTTP_UNAVAILABLE, "internal_error") from exc
        try:
            await self._documents.add(record)
        except Exception:
            # No record would ever point at the file, so the expiry job could never find it.
            await self._discard(key)
            raise

    async def _discard(self, key: str) -> None:
        try:
            await self._files.delete(key)
        except FileStoreError as exc:
            logger.error("orphaned file %s not removed: %s", key, type(exc).__name__)

    async def status(self, subject: Subject, doc_id: str) -> Document:
        self._require_user(subject)
        record = await self._documents.get(doc_id, subject.id)
        if record is None:
            raise DocumentNotFoundError
        return _view(record)

    async def load(self, subject: Subject, doc_ids: Sequence[str]) -> tuple[Attachment, ...]:
        """The text of the caller's ready documents, in the order asked."""
        if doc_ids:
            self._require_user(subject)
        loaded: list[Attachment] = []
        for doc_id in dict.fromkeys(doc_ids):
            record = await self._documents.get(doc_id, subject.id)
            if record is None:
                raise DocumentNotFoundError
            if record.status != "ready":
                raise DocumentNotReadyError
            pages = await load_pages(self._files, text_key(record.user_id, doc_id))
            if pages is None:
                logger.error("document %s: text is missing from the store", doc_id)
                raise DocumentNotFoundError
            loaded.append(
                Attachment(
                    doc_id,
                    record.filename,
                    tuple(pages),
                    record.tokens or 0,
                    record.kind,
                    record.size_bytes,
                    record.expires_at,
                )
            )
        if sum(a.tokens for a in loaded) > self._direct_max_tokens:
            # RAG mode would take over here once it exists.
            raise AttachmentsTooLargeError(ATTACHMENTS_TOO_LARGE_MESSAGE)
        return tuple(loaded)

    async def wait_idle(self) -> None:
        """Until the reads that are running have ended. For shutdown and for tests."""
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def fail_pending(self) -> int:
        """At start: reads that were running when the last process stopped never finish."""
        return await self._documents.fail_pending("internal_error")

    async def delete_expired(self) -> int:
        expired = await self._documents.delete_expired(self._clock.now())
        for record in expired:
            await delete_document(self._files, record.doc_id, record.user_id, record.sha256)
        return len(expired)
