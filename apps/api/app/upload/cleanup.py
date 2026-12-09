"""Delete expired documents and their files now and then, for as long as the server runs."""

import asyncio
import logging

from app.upload.service import UploadService

logger = logging.getLogger(__name__)


async def run_cleanup(service: UploadService, interval_s: float) -> None:
    """Never ends by itself: cancel it at shutdown."""
    while True:
        try:
            removed = await service.delete_expired()
            if removed:
                logger.info("removed %d expired documents", removed)
        except Exception as exc:
            logger.error("document cleanup failed: %s", type(exc).__name__)
        await asyncio.sleep(interval_s)
