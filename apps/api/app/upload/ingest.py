"""Read one uploaded file in the background: pending -> ready or failed."""

import logging
from dataclasses import dataclass, replace
from datetime import date

from ingestion.attachments.inspect import FileKind
from ingestion.attachments.reader import AttachmentReader, OcrPageLimitError
from ingestion.attachments.stored import (
    cache_key,
    estimate_tokens,
    load_pages,
    original_key,
    save_pages,
    text_key,
)
from ports.clock import Clock
from ports.daily_cost import DailyCost, DailyCostRepository
from ports.document_repository import DocumentRecord, DocumentRepository
from ports.errors import BudgetExceededError, PortError
from ports.file_store import FileStore
from ports.usage_meter import RunMeter, RunUsage
from ports.vision_ocr import PageText

logger = logging.getLogger(__name__)

ERROR_OCR = "ocr_failed"
ERROR_INTERNAL = "internal_error"


@dataclass(frozen=True)
class IngestSettings:
    chars_per_token: float


@dataclass(frozen=True)
class CostBooking:
    """Where the money of a background read goes: a scope of its own, then the day's total."""

    meter: RunMeter
    daily_cost: DailyCostRepository
    clock: Clock


class Ingestor:
    def __init__(
        self,
        reader: AttachmentReader,
        files: FileStore,
        documents: DocumentRepository,
        settings: IngestSettings,
        costs: CostBooking,
    ) -> None:
        self._costs = costs
        self._reader = reader
        self._files = files
        self._documents = documents
        self._settings = settings

    async def run(self, document: DocumentRecord, kind: FileKind) -> None:
        """Never raises: the outcome is the status. Only ids and error types are logged."""
        # No chat run surrounds this task, so it counts its own spend and books it at the end,
        # whether the read worked or not: the provider charged either way.
        day = self._costs.clock.now().date()
        with self._costs.meter.run_scope() as usage:
            try:
                await self._read(document, kind)
            finally:
                await self._book(day, usage, document.doc_id)

    async def _book(self, day: date, usage: RunUsage, doc_id: str) -> None:
        try:
            await self._costs.daily_cost.add(day, DailyCost.of(usage))
        except Exception as exc:
            logger.error("document %s: cost not booked: %s", doc_id, type(exc).__name__)

    async def _read(self, document: DocumentRecord, kind: FileKind) -> None:
        try:
            pages = await self._pages(document, kind)
            if not any(page.text for page in pages):
                await self._fail(document, ERROR_OCR)
                return
            await save_pages(self._files, text_key(document.user_id, document.doc_id), pages)
            tokens = estimate_tokens(pages, self._settings.chars_per_token)
            ready = replace(document, status="ready", pages=len(pages), pages_done=len(pages))
            await self._documents.update(replace(ready, tokens=tokens))
        except (PortError, BudgetExceededError, OcrPageLimitError) as exc:
            logger.error("document %s: reading failed: %s", document.doc_id, type(exc).__name__)
            await self._fail(document, ERROR_OCR)
        except Exception as exc:
            logger.error("document %s: failed: %s", document.doc_id, type(exc).__name__)
            await self._fail(document, ERROR_INTERNAL)

    async def _pages(self, document: DocumentRecord, kind: FileKind) -> list[PageText]:
        cached = await load_pages(self._files, cache_key(document.user_id, document.sha256))
        if cached is not None:
            return cached
        data = await self._files.get(original_key(document.user_id, document.doc_id))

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
