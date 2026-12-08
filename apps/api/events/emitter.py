"""Numbers and timestamps the events of one run, and guarantees blocks are closed."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from events.schema import (
    Block,
    BlockDelta,
    BlockStart,
    BlockStop,
    Delta,
    ErrorEvent,
    RunDelta,
    RunStart,
    RunStop,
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

    def _next(self) -> tuple[int, datetime]:
        self._seq += 1
        return self._seq, self._clock.now()

    async def run_start(self) -> None:
        seq, ts = self._next()
        await self._sink.emit(RunStart(run_id=self.run_id, seq=seq, ts=ts))

    async def run_stop(self, usage: Usage) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            RunDelta(run_id=self.run_id, seq=seq, ts=ts, usage=usage, stop_reason="end_turn")
        )
        seq, ts = self._next()
        await self._sink.emit(RunStop(run_id=self.run_id, seq=seq, ts=ts))

    async def error(
        self, code: Literal["upstream_error", "internal_error"], retryable: bool
    ) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            ErrorEvent(run_id=self.run_id, seq=seq, ts=ts, code=code, retryable=retryable)
        )

    async def delta(self, block_id: str, delta: Delta) -> None:
        seq, ts = self._next()
        await self._sink.emit(
            BlockDelta(run_id=self.run_id, seq=seq, ts=ts, id=block_id, delta=delta)
        )

    @asynccontextmanager
    async def block(self, block: Block) -> AsyncIterator[str]:
        """Emit block_start, then block_stop even if the body raises."""
        self._blocks += 1
        block_id = f"b{self._blocks}"
        seq, ts = self._next()
        await self._sink.emit(
            BlockStart(run_id=self.run_id, seq=seq, ts=ts, id=block_id, block=block)
        )
        try:
            yield block_id
        finally:
            seq, ts = self._next()
            await self._sink.emit(BlockStop(run_id=self.run_id, seq=seq, ts=ts, id=block_id))
