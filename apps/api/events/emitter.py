"""Numbers and timestamps the events of one run, and guarantees blocks are closed."""

from collections.abc import AsyncIterator, Sequence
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
    StatusDelta,
    StepBlock,
    StepStatus,
    TitleEvent,
    Usage,
)
from events.step_labels import (
    NOTHING_FOUND_DETAIL,
    NOTHING_FOUND_LABEL,
    STEP_KINDS,
    StepName,
    articles_detail,
    found_articles,
)
from events.step_narrator import StepNarrator, StepTicket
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
        self._narrator = StepNarrator(run_id)
        self._tickets: dict[str, StepTicket] = {}
        self._ended: set[str] = set()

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

    async def error(self, code: ErrorCode, retryable: bool, message: str | None = None) -> None:
        """`message` replaces the usual sentence of the code; never build it from an exception."""
        seq, ts = self._next()
        await self._sink.emit(
            ErrorEvent(
                run_id=self.run_id,
                seq=seq,
                ts=ts,
                code=code,
                message=message or ERROR_MESSAGES[code],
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

    async def begin_step(
        self, step: StepName, subject: str | None = None, parent_id: str | None = None
    ) -> str:
        """Open a step with its "running" wording; end it with `end_step`, then close it."""
        ticket = self._narrator.pick(step, subject)
        block = StepBlock(
            kind=STEP_KINDS[step], label=self._narrator.running_label(ticket), status="running"
        )
        block_id = await self.open_block(block, parent_id)
        self._tickets[block_id] = ticket
        return block_id

    async def end_step(
        self,
        block_id: str,
        *,
        articles: Sequence[int] | None = None,
        detail: str | None = None,
        status: StepStatus = "done",
    ) -> None:
        """Say how a step ended, on the same block id. `articles` are the numbers it found."""
        if block_id in self._ended:
            return
        self._ended.add(block_id)
        ticket = self._tickets[block_id]
        if status == "error":
            label = self._narrator.error_label(ticket)
        elif articles is not None and not articles:
            label, detail = NOTHING_FOUND_LABEL, NOTHING_FOUND_DETAIL
        elif articles is not None:
            label = self._narrator.done_label(ticket, found_articles(len(articles)))
            detail = articles_detail(articles)
        else:
            label = self._narrator.done_label(ticket)
        found = list(articles) if articles is not None and status == "done" else None
        await self.delta(
            block_id,
            StatusDelta(text=detail or "", label=label, step_status=status, article_ids=found),
        )

    async def end_step_with(
        self, block_id: str, label: str, detail: str, status: StepStatus
    ) -> None:
        """End a step with a fixed sentence: a refusal or a warning has no variants."""
        if block_id in self._ended:
            return
        self._ended.add(block_id)
        await self.delta(block_id, StatusDelta(text=detail, label=label, step_status=status))

    @asynccontextmanager
    async def step(
        self, step: StepName, subject: str | None = None, parent_id: str | None = None
    ) -> AsyncIterator[str]:
        """A step that ends as "error" when its body raises, and is always closed.

        The error status is written only if the body has not ended the step itself.
        """
        block_id = await self.begin_step(step, subject, parent_id)
        try:
            yield block_id
            await self.end_step(block_id)  # no-op when the body already ended it
        except BaseException:
            await self.end_step(block_id, status="error")
            raise
        finally:
            await self.close_block(block_id)
