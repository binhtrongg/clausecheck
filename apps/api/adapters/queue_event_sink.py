"""Event sink backed by an asyncio queue, one per run, drained by the SSE endpoint."""

import asyncio
from collections.abc import AsyncIterator

from events.schema import Event


class QueueEventSink:
    def __init__(self) -> None:
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()

    async def emit(self, event: Event) -> None:
        await self._queue.put(event)

    async def close(self) -> None:
        await self._queue.put(None)

    async def stream(self) -> AsyncIterator[Event]:
        while (event := await self._queue.get()) is not None:
            yield event
