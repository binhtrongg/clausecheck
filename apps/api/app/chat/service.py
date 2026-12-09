"""The life of one run: take a use, run the pipeline, give the use back on our failures, record."""

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from datetime import datetime

from agent.answer import Answer, AnswerPipeline
from app.auth.subject import Subject
from app.quota.service import QuotaService, QuotaTicket
from events.emitter import RunEmitter
from events.schema import ErrorCode, Event
from ports.clock import Clock
from ports.daily_cost import DailyCost, DailyCostRepository
from ports.errors import BudgetExceededError, PortError
from ports.event_sink import StreamingEventSink
from ports.run_log import RunLog, RunRecord, RunStatus
from ports.usage_meter import RunMeter, RunUsage

logger = logging.getLogger(__name__)

# Statuses that are our fault or our provider's: the caller gets the use back.
REFUNDED_STATUSES: frozenset[RunStatus] = frozenset(
    {"budget_exceeded", "upstream_error", "internal_error"}
)


@dataclass(frozen=True)
class Caller:
    subject: Subject
    address: str


@dataclass(frozen=True)
class ChatDependencies:
    pipeline: AnswerPipeline
    meter: RunMeter
    clock: Clock
    new_event_sink: Callable[[], StreamingEventSink]
    run_log: RunLog
    quota: QuotaService
    daily_cost: DailyCostRepository


@dataclass
class _Run:
    run_id: str
    caller: Caller
    started_at: datetime
    usage: RunUsage
    status: RunStatus = "completed"
    answer: Answer | None = None
    ticket: QuotaTicket | None = None


class ChatService:
    def __init__(self, dependencies: ChatDependencies) -> None:
        self._deps = dependencies
        # Keeps a cancelled run alive until it has been recorded.
        self._tasks: set[asyncio.Task[None]] = set()

    async def stream(self, question: str, caller: Caller) -> AsyncGenerator[Event]:
        """Yield each event as it happens; stop the run if the client goes away."""
        sink = self._deps.new_event_sink()
        task = asyncio.create_task(self._run(question, caller, sink))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        try:
            async for event in sink.stream():
                yield event
            await task
        finally:
            task.cancel()

    async def _run(self, question: str, caller: Caller, sink: StreamingEventSink) -> None:
        emitter = RunEmitter(sink, self._deps.clock, run_id=f"r_{uuid.uuid4().hex}")
        with self._deps.meter.run_scope() as usage:
            run = _Run(emitter.run_id, caller, self._deps.clock.now(), usage)
            try:
                await self._admit_and_answer(question, emitter, run)
            except asyncio.CancelledError:
                # A cancelled run keeps its use: the work was started.
                run.status = "cancelled"
                raise
            finally:
                await self._record(run)
                await sink.close()

    async def _admit_and_answer(self, question: str, emitter: RunEmitter, run: _Run) -> None:
        run.ticket = await self._deps.quota.consume(
            run.caller.subject, run.caller.address, "questions"
        )
        await emitter.run_start()
        if run.ticket is None:
            run.status = "quota_exceeded"
            await emitter.error("quota_exceeded", retryable=False)
            return
        await emitter.quota_update(run.ticket.remaining)
        await self._answer(question, emitter, run)

    async def _answer(self, question: str, emitter: RunEmitter, run: _Run) -> None:
        try:
            run.answer = await self._deps.pipeline.run(question, emitter)
        except BudgetExceededError as exc:
            logger.error("run %s: budget exceeded: %s", run.run_id, exc)
            await self._fail(emitter, run, "budget_exceeded", retryable=False)
        except PortError as exc:
            logger.error("run %s: upstream failure: %s", run.run_id, exc)
            await self._fail(emitter, run, "upstream_error", retryable=True)
        except Exception as exc:
            # Only the type is logged: messages of unexpected errors may quote user content.
            logger.error("run %s failed: %s", run.run_id, type(exc).__name__)
            await self._fail(emitter, run, "internal_error", retryable=False)

    async def _fail(
        self, emitter: RunEmitter, run: _Run, status: RunStatus, *, retryable: bool
    ) -> None:
        run.status = status
        if run.ticket is not None and status in REFUNDED_STATUSES:
            await emitter.quota_update(await self._deps.quota.refund(run.ticket))
        await emitter.error(_error_code(status), retryable=retryable)

    async def _record(self, run: _Run) -> None:
        elapsed = self._deps.clock.now() - run.started_at
        search = run.answer.search if run.answer else None
        record = RunRecord(
            run_id=run.run_id,
            subject_id=run.caller.subject.id,
            status=run.status,
            latency_ms=int(elapsed.total_seconds() * 1000),
            tokens_in=run.usage.input_tokens,
            tokens_out=run.usage.output_tokens,
            created_at=run.started_at,
            tool_calls=len(search.tool_calls) if search else 0,
        )
        try:
            await self._deps.run_log.record(record)
            # Money was spent even when the run failed or was cancelled.
            cost = DailyCost(run.usage.cost_usd, run.usage.neurons)
            await self._deps.daily_cost.add(run.started_at.date(), cost)
        except Exception as exc:
            # The user already has the answer; a lost log row must not turn it into a failure.
            logger.error("run %s not recorded: %s", run.run_id, type(exc).__name__)


def _error_code(status: RunStatus) -> ErrorCode:
    codes: dict[RunStatus, ErrorCode] = {
        "budget_exceeded": "budget_exceeded",
        "upstream_error": "upstream_error",
        "internal_error": "internal_error",
        "quota_exceeded": "quota_exceeded",
    }
    return codes[status]
