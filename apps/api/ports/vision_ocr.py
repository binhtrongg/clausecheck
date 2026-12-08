"""VisionOCR port: images or scanned PDFs to text, page by page."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PageText:
    """`page_no` starts at 1."""

    page_no: int
    text: str


class VisionOCR(Protocol):
    model_id: str

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]: ...
