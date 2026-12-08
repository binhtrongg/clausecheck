"""Fake OCR: treats the input bytes as UTF-8 text and returns one page. No network calls."""

from ports.vision_ocr import PageText


class FakeOCR:
    model_id = "fake/utf8-passthrough"

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        return [PageText(page_no=1, text=data.decode("utf-8", errors="replace"))]
