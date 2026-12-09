"""Read one uploaded file in the background: pending -> ready or failed."""

import logging
from dataclasses import dataclass, replace

from ingestion.attachments.inspect import FileKind
from ingestion.attachments.reader import AttachmentReader
from ingestion.attachments.stored import (
    cache_key,
    estimate_tokens,
    load_pages,
    original_key,
    save_pages,
    text_key,
)
from ports.document_repository import DocumentRecord, DocumentRepository
from ports.errors import BudgetExceededError, PortError
from ports.file_store import FileStore
from ports.vision_ocr import PageText

logger = logging.getLogger(__name__)

ERROR_OCR = "ocr_failed"
ERROR_INTERNAL = "internal_error"


@dataclass(frozen=True)
class IngestSettings:
    chars_per_token: float


class Ingestor:
    def __init__(
        self,
        reader: AttachmentReader,
        files: FileStore,
        documents: DocumentRepository,
        settings: IngestSettings,
    ) -> None:
        self._reader = reader
        self._files = files
        self._documents = documents
        self._settings = settings

    async def run(self, document: DocumentRecord, kind: FileKind) -> None:
        """Never raises: the outcome is the status. Only ids and error types are logged."""
        try:
            pages = await self._pages(document, kind)
            if not any(page.text for page in pages):
                await self._fail(document, ERROR_OCR)
                return
            await save_pages(self._files, text_key(document.doc_id), pages)
            tokens = estimate_tokens(pages, self._settings.chars_per_token)
            ready = replace(document, status="ready", pages=len(pages), pages_done=len(pages))
            await self._documents.update(replace(ready, tokens=tokens))
        except (PortError, BudgetExceededError) as exc:
            logger.error("document %s: reading failed: %s", document.doc_id, type(exc).__name__)
            await self._fail(document, ERROR_OCR)
        except Exception as exc:
            logger.error("document %s: failed: %s", document.doc_id, type(exc).__name__)
            await self._fail(document, ERROR_INTERNAL)

    async def _pages(self, document: DocumentRecord, kind: FileKind) -> list[PageText]:
        cached = await load_pages(self._files, cache_key(document.user_id, document.sha256))
        if cached is not None:
            return cached
        data = await self._files.get(original_key(document.doc_id))

        async def progress(done: int) -> None:
            await self._documents.update(replace(document, pages_done=done))

        pages = await self._reader.read(data, kind, progress)
        await save_pages(self._files, cache_key(document.user_id, document.sha256), pages)
        return pages

    async def _fail(self, document: DocumentRecord, code: str) -> None:
        failed = replace(document, status="failed", error_code=code)
        try:
            await self._documents.update(failed)
        except Exception as exc:
            logger.error("document %s: status not saved: %s", document.doc_id, type(exc).__name__)
