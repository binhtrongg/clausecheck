"""Numbers and timestamps the events of one run, and guarantees blocks are closed."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from events.messages import ERROR_MESSAGES
from events.schema import (
    Block,
    BlockDelta,
    BlockStart,
    BlockStop,
    Delta,
    ErrorCode,
    ErrorEvent,
    QuotaUpdate,
    RunDelta,
    RunStart,
    RunStop,
    TitleEvent,
    Usage,
)
from ports.clock import Clock
from ports.event_sink import EventSink


class RunEmitter:
    def __init__(self, sink: EventSink, clock: Clock, run_id: str) -> None:
        self._sink = sink
        self._clock = clock
        self.run_id = run_id
        self._seq = 0
        self._blocks = 0
        self._started = False

    def _next(self) -> tuple[int, datetime]:
        self._seq += 1
        return self._seq, self._clock.now()

    async def run_start(self, conversation_id: str | None = None) -> None:
        if self._started:
            return
        self._started = True
        seq, ts = self._next()
        await self._sink.emit(
            RunStart(run_id=self.run_id, seq=seq, ts=ts, conversation_id=conversation_id)
        )

    async def quota_update(self, remaining: int) -> None:
        seq, ts = self._next()
        await self._sink.emit(QuotaUpdate(run_id=self.run_id, seq=seq, ts=ts, remaining=remaining))

    async def title(self, conversation_id: str, title: str) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            TitleEvent(
                run_id=self.run_id, seq=seq, ts=ts, conversation_id=conversation_id, title=title
            )
        )

    async def run_stop(self, usage: Usage) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            RunDelta(run_id=self.run_id, seq=seq, ts=ts, usage=usage, stop_reason="end_turn")
        )
        seq, ts = self._next()
        await self._sink.emit(RunStop(run_id=self.run_id, seq=seq, ts=ts))

    async def error(self, code: ErrorCode, retryable: bool) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            ErrorEvent(
                run_id=self.run_id,
                seq=seq,
                ts=ts,
                code=code,
                message=ERROR_MESSAGES[code],
                retryable=retryable,
            )
        )

    async def delta(self, block_id: str, delta: Delta) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            BlockDelta(run_id=self.run_id, seq=seq, ts=ts, id=block_id, delta=delta)
        )

    @asynccontextmanager
    async def block(self, block: Block, parent_id: str | None = None) -> AsyncIterator[str]:
        """Emit block_start, then block_stop even if the body raises."""
        block_id = await self.open_block(block, parent_id)
        try:
            yield block_id
        finally:
            await self.close_block(block_id)

    async def open_block(self, block: Block, parent_id: str | None = None) -> str:
        """For blocks whose start and end arrive separately; the caller must close them."""
        self._blocks += 1
        block_id = f"b{self._blocks}"
        seq, ts = self._next()
        await self._sink.emit(
            BlockStart(
                run_id=self.run_id,
                seq=seq,
                ts=ts,
                id=block_id,
                parent_id=parent_id,
                block=block,
            )
        )
        return block_id

    async def close_block(self, block_id: str) -> None:
        seq, ts = self._next()
        await self._sink.emit(BlockStop(run_id=self.run_id, seq=seq, ts=ts, id=block_id))
