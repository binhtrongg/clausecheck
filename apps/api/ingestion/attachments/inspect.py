"""First look at an upload: what it really is, and whether it is allowed (DESIGN 10.1b).

The type comes from the first bytes, never from the file name or the declared content type.
"""

import io
from dataclasses import dataclass
from enum import StrEnum

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import PdfminerException
from PIL import Image, UnidentifiedImageError

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
PDF_MAGIC = b"%PDF-"

# Names that make a PDF active or hide a payload. The scan is on the raw bytes, so names inside
# compressed object streams are missed: a heuristic that catches the plain cases. [kiểm tra]
PDF_RISK_MARKERS = (
    b"/Encrypt",
    b"/JavaScript",
    b"/JS",
    b"/EmbeddedFile",
    b"/Launch",
)


class FileKind(StrEnum):
    PDF = "application/pdf"
    PNG = "image/png"
    JPEG = "image/jpeg"


class RejectedFileError(Exception):
    """The file is refused. `too_large` is for size limits, `unsupported` for everything else."""

    def __init__(self, reason: str, *, too_large: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.too_large = too_large


@dataclass(frozen=True)
class UploadLimits:
    max_bytes: int
    max_pages: int
    max_image_pixels: int


@dataclass(frozen=True)
class FileInfo:
    kind: FileKind
    pages: int


def sniff(data: bytes) -> FileKind | None:
    if data.startswith(PDF_MAGIC):
        return FileKind.PDF
    if data.startswith(PNG_MAGIC):
        return FileKind.PNG
    if data.startswith(JPEG_MAGIC):
        return FileKind.JPEG
    return None


def inspect_file(data: bytes, limits: UploadLimits) -> FileInfo:
    """Raise RejectedFileError for a file that must not be read; else its kind and page count."""
    if len(data) > limits.max_bytes:
        raise RejectedFileError("file too large", too_large=True)
    kind = sniff(data)
    if kind is None:
        raise RejectedFileError("unsupported file type")
    if kind is FileKind.PDF:
        return FileInfo(kind, _pdf_pages(data, limits))
    _check_image(data, limits)
    return FileInfo(kind, 1)


def _pdf_pages(data: bytes, limits: UploadLimits) -> int:
    risky = [marker for marker in PDF_RISK_MARKERS if marker in data]
    if risky:
        raise RejectedFileError("pdf with encryption, scripts or embedded files")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = len(pdf.pages)
    except (PdfminerException, PDFSyntaxError, ValueError, OSError) as exc:
        raise RejectedFileError("unreadable pdf") from exc
    if pages == 0:
        raise RejectedFileError("pdf without pages")
    if pages > limits.max_pages:
        raise RejectedFileError("too many pages", too_large=True)
    return pages


def _check_image(data: bytes, limits: UploadLimits) -> None:
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
    except (UnidentifiedImageError, OSError) as exc:
        raise RejectedFileError("unreadable image") from exc
    if width * height > limits.max_image_pixels:
        raise RejectedFileError("image too large", too_large=True)
