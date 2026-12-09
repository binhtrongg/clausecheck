"""Delete expired conversations now and then, for as long as the server runs."""

import asyncio
import logging

from app.conversation.service import ConversationService

logger = logging.getLogger(__name__)


async def run_cleanup(service: ConversationService, interval_s: float) -> None:
    """Never ends by itself: cancel it at shutdown."""
    while True:
        try:
            removed = await service.delete_expired()
            if removed:
                logger.info("removed %d expired conversations", removed)
        except Exception as exc:
            # The next round tries again; only the type is logged, never any content.
            logger.error("conversation cleanup failed: %s", type(exc).__name__)
        await asyncio.sleep(interval_s)
