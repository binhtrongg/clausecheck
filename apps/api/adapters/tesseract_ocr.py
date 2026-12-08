"""VisionOCR adapter for a local Tesseract binary (fallback, free)."""

import asyncio

from ports.errors import PortError
from ports.vision_ocr import PageText

IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp", "image/gif"})


class TesseractOCR:
    def __init__(self, *, command: str = "tesseract", language: str = "vie") -> None:
        self._command = command
        self._language = language
        self.model_id = f"tesseract/{language}"

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        if mime_type not in IMAGE_TYPES:
            raise PortError(f"unsupported image type {mime_type!r}")
        try:
            process = await asyncio.create_subprocess_exec(
                self._command,
                "stdin",
                "stdout",
                "-l",
                self._language,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise PortError(f"cannot run {self._command}: {exc}") from exc
        output, errors = await process.communicate(data)
        if process.returncode:
            raise PortError(f"tesseract failed: {errors.decode(errors='replace')[:300]}")
        return [PageText(page_no=1, text=output.decode("utf-8"))]
