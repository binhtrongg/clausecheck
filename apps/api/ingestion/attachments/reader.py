"""Read an attachment page by page: text layer when there is one, OCR when there is not."""

import asyncio
import io
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import pdfplumber

from ingestion.attachments.inspect import FileKind
from ports.vision_ocr import PageText, VisionOCR

# pdfminer logs every text operator, which is the file's own text, at DEBUG. Pin it so that a
# debug log level elsewhere cannot write a contract into the logs.
for _noisy in ("pdfminer", "pdfplumber"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

PNG_MIME = "image/png"
PageDone = Callable[[int], Awaitable[None]]


@dataclass(frozen=True)
class ReaderSettings:
    # A page with fewer characters than this has no usable text layer and goes to OCR.
    min_text_chars: int
    render_dpi: int
    # Pages sent to OCR at the same time.
    ocr_concurrency: int
    # Most pages of one document that may go to OCR; more is refused before any call is paid.
    ocr_max_pages: int


class OcrPageLimitError(Exception):
    """The document needs more OCR pages than the configured limit."""


@dataclass(frozen=True)
class _RawPage:
    page_no: int
    text: str
    # Set when the page has no text layer: the page as an image, for OCR.
    image_png: bytes | None


def _read_pdf_pages(data: bytes, settings: ReaderSettings) -> list[_RawPage]:
    """Blocking; run it in a thread."""
    pages: list[_RawPage] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").strip()
            if len(text) >= settings.min_text_chars:
                pages.append(_RawPage(number, text, None))
                continue
            buffer = io.BytesIO()
            page.to_image(resolution=settings.render_dpi).original.save(buffer, format="PNG")
            pages.append(_RawPage(number, text, buffer.getvalue()))
    return pages


class AttachmentReader:
    def __init__(self, ocr: VisionOCR, settings: ReaderSettings) -> None:
        self._ocr = ocr
        self._settings = settings

    async def read(self, data: bytes, kind: FileKind, on_page: PageDone) -> list[PageText]:
        """Pages in order. `on_page(done)` is told how many pages are finished."""
        if kind is not FileKind.PDF:
            text = await self._ocr_text(data, kind.value)
            await on_page(1)
            return [PageText(1, text)]
        raw = await asyncio.to_thread(_read_pdf_pages, data, self._settings)
        needed = sum(1 for page in raw if page.image_png is not None)
        if needed > self._settings.ocr_max_pages:
            raise OcrPageLimitError(
                f"{needed} pages need OCR, limit {self._settings.ocr_max_pages}"
            )
        gate = asyncio.Semaphore(self._settings.ocr_concurrency)
        finished = 0

        async def one(page: _RawPage) -> PageText:
            nonlocal finished
            text = page.text
            if page.image_png is not None:
                async with gate:
                    text = await self._ocr_text(page.image_png, PNG_MIME)
            finished += 1
            await on_page(finished)
            return PageText(page.page_no, text)

        return list(await asyncio.gather(*(one(page) for page in raw)))

    async def _ocr_text(self, image: bytes, mime_type: str) -> str:
        pages = await self._ocr.extract(image, mime_type)
        return "\n".join(page.text for page in pages).strip()
