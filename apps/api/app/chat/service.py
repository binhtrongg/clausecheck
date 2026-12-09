"""The life of one run: run the pipeline, report failures, record the run."""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime

from agent.answer import Answer, AnswerPipeline
from events.emitter import RunEmitter
from events.schema import Event
from ports.clock import Clock
from ports.errors import BudgetExceededError, PortError
from ports.event_sink import StreamingEventSink
from ports.run_log import RunLog, RunRecord, RunStatus
from ports.usage_meter import RunMeter, RunUsage

logger = logging.getLogger(__name__)

# Until sign-in exists, every run belongs to the same unnamed subject.
ANONYMOUS_SUBJECT = "anonymous"


@dataclass(frozen=True)
class ChatDependencies:
    pipeline: AnswerPipeline
    meter: RunMeter
    clock: Clock
    new_event_sink: Callable[[], StreamingEventSink]
    run_log: RunLog


@dataclass
class _Run:
    run_id: str
    started_at: datetime
    usage: RunUsage
    status: RunStatus = "completed"
    answer: Answer | None = None


class ChatService:
    def __init__(self, dependencies: ChatDependencies) -> None:
        self._deps = dependencies
        # Keeps a cancelled run alive until it has been recorded.
        self._tasks: set[asyncio.Task[None]] = set()

    async def stream(self, question: str) -> AsyncIterator[Event]:
        """Yield each event as it happens; stop the run if the client goes away."""
        sink = self._deps.new_event_sink()
        task = asyncio.create_task(self._run(question, sink))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        try:
            async for event in sink.stream():
                yield event
            await task
        finally:
            task.cancel()

    async def _run(self, question: str, sink: StreamingEventSink) -> None:
        emitter = RunEmitter(sink, self._deps.clock, run_id=f"r_{uuid.uuid4().hex}")
        with self._deps.meter.run_scope() as usage:
            run = _Run(emitter.run_id, self._deps.clock.now(), usage)
            try:
                await self._answer(question, emitter, run)
            except asyncio.CancelledError:
                run.status = "cancelled"
                raise
            finally:
                await self._record(run)
                await sink.close()

    async def _answer(self, question: str, emitter: RunEmitter, run: _Run) -> None:
        try:
            run.answer = await self._deps.pipeline.run(question, emitter)
        except BudgetExceededError as exc:
            logger.error("run %s: budget exceeded: %s", run.run_id, exc)
            run.status = "budget_exceeded"
            await emitter.error("budget_exceeded", retryable=False)
        except PortError as exc:
            logger.error("run %s: upstream failure: %s", run.run_id, exc)
            run.status = "upstream_error"
            await emitter.error("upstream_error", retryable=True)
        except Exception as exc:
            # Only the type is logged: messages of unexpected errors may quote user content.
            logger.error("run %s failed: %s", run.run_id, type(exc).__name__)
            run.status = "internal_error"
            await emitter.error("internal_error", retryable=False)

    async def _record(self, run: _Run) -> None:
        elapsed = self._deps.clock.now() - run.started_at
        search = run.answer.search if run.answer else None
        record = RunRecord(
            run_id=run.run_id,
            subject_id=ANONYMOUS_SUBJECT,
            status=run.status,
            latency_ms=int(elapsed.total_seconds() * 1000),
            tokens_in=run.usage.input_tokens,
            tokens_out=run.usage.output_tokens,
            created_at=run.started_at,
            tool_calls=len(search.tool_calls) if search else 0,
        )
        try:
            await self._deps.run_log.record(record)
        except Exception as exc:
            # The user already has the answer; a lost log row must not turn it into a failure.
            logger.error("run %s not recorded: %s", run.run_id, type(exc).__name__)
