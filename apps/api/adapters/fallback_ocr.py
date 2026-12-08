"""Use a second VisionOCR when the first one fails."""

import logging

from ports.errors import PortError
from ports.vision_ocr import PageText, VisionOCR

logger = logging.getLogger(__name__)


class FallbackOCR:
    def __init__(self, primary: VisionOCR, backup: VisionOCR) -> None:
        self._primary = primary
        self._backup = backup
        self.model_id = f"{primary.model_id}|{backup.model_id}"

    async def extract(self, data: bytes, mime_type: str) -> list[PageText]:
        try:
            return await self._primary.extract(data, mime_type)
        except PortError as exc:
            logger.warning(
                "OCR %s failed, using %s: %s", self._primary.model_id, self._backup.model_id, exc
            )
            return await self._backup.extract(data, mime_type)
