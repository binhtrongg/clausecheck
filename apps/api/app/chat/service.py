"""The life of one run: admit it, answer it, store it, give the use back on our failures."""

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from agent.answer import Answer, AnswerPipeline
from agent.context import RunContext
from app.auth.subject import Subject
from app.chat.outcome import attachment_texts, error_code, message_status
from app.chat.screening import Screened, Screener
from app.chat.transcript import TranscriptSink
from app.conversation.service import ConversationService, Reply
from app.quota.service import QuotaService, QuotaTicket
from app.upload.errors import DocumentNotFoundError
from app.upload.service import Attachment, UploadService
from events.emitter import RunEmitter
from events.schema import Event
from ports.clock import Clock
from ports.conversation_repository import ConversationRecord
from ports.daily_cost import DailyCost, DailyCostRepository
from ports.errors import BudgetExceededError, PortError
from ports.event_sink import StreamingEventSink
from ports.llm_client import ChatMessage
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
    conversations: ConversationService
    screener: Screener
    # None when attachments are not set up: any document id is then not found.
    uploads: UploadService | None
    # A run that takes longer is stopped; it must be shorter than the conversation lock.
    run_max_seconds: float


@dataclass(frozen=True)
class OpenedChat:
    """A question that passed the checks that come before the stream: the owner and the lock."""

    question: str
    caller: Caller
    run_id: str
    conversation: ConversationRecord | None
    history: tuple[ChatMessage, ...]
    # Ready documents of the caller, already checked before the stream opens.
    attachments: tuple[Attachment, ...] = ()


@dataclass
class _Run:
    opened: OpenedChat
    started_at: datetime
    usage: RunUsage
    transcript: TranscriptSink
    status: RunStatus = "completed"
    answer: Answer | None = None
    ticket: QuotaTicket | None = None
    # The conversation this run holds the lock of; None until there is one.
    conversation: ConversationRecord | None = None
    # True once the question is stored; before that the lock is only released.
    admitted: bool = False


class ChatService:
    def __init__(self, dependencies: ChatDependencies) -> None:
        self._deps = dependencies
        # Keeps a cancelled run alive until it has been recorded.
        self._tasks: set[asyncio.Task[None]] = set()

    async def open(
        self,
        question: str,
        caller: Caller,
        conversation_id: str | None,
        document_ids: Sequence[str] = (),
    ) -> OpenedChat:
        """Raise a not-found, busy, not-ready or too-large error before anything streams."""
        run_id = f"r_{uuid.uuid4().hex}"
        # Documents first: a refusal here must not leave the conversation locked.
        attachments: tuple[Attachment, ...] = ()
        if document_ids:
            if self._deps.uploads is None:
                raise DocumentNotFoundError
            attachments = await self._deps.uploads.load(caller.subject, document_ids)
        if conversation_id is None:
            return OpenedChat(question, caller, run_id, None, (), attachments)
        record, history = await self._deps.conversations.open_existing(
            caller.subject, conversation_id, run_id
        )
        return OpenedChat(question, caller, run_id, record, history, attachments)

    async def stream(self, opened: OpenedChat) -> AsyncGenerator[Event]:
        """Yield each event as it happens; stop the run if the client goes away."""
        sink = self._deps.new_event_sink()
        task = asyncio.create_task(self._run(opened, sink))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        try:
            async for event in sink.stream():
                yield event
            await task
        finally:
            task.cancel()

    async def _run(self, opened: OpenedChat, sink: StreamingEventSink) -> None:
        transcript = TranscriptSink(sink)
        emitter = RunEmitter(transcript, self._deps.clock, run_id=opened.run_id)
        with self._deps.meter.run_scope() as usage:
            run = _Run(opened, self._deps.clock.now(), usage, transcript)
            run.conversation = opened.conversation
            await self._record_start(run)
            try:
                await self._admit_and_answer(emitter, run)
            except asyncio.CancelledError:
                # A cancelled run keeps its use: the work was started.
                run.status = "cancelled"
                raise
            finally:
                await self._settle(run)
                await sink.close()

    async def _admit_and_answer(self, emitter: RunEmitter, run: _Run) -> None:
        caller = run.opened.caller
        run.ticket = await self._deps.quota.consume(caller.subject, caller.address, "questions")
        if run.ticket is None:
            # Nothing is stored for a run that was turned away.
            await self._turn_away(emitter, run)
            return
        screened = await self._deps.screener.screen(
            run.opened.question, run.opened.history, attachment_texts(run.opened.attachments)
        )
        if screened.blocked:
            await self._block(emitter, run, screened, run.ticket.remaining)
            return
        await self._open_conversation(run)
        await emitter.run_start(run.conversation.id if run.conversation else None)
        await emitter.quota_update(run.ticket.remaining)
        await self._deps.screener.report(emitter, screened)
        await self._answer(emitter, run, screened)

    async def _turn_away(self, emitter: RunEmitter, run: _Run) -> None:
        run.status = "quota_exceeded"
        existing = await self._drop_conversation(run)
        await emitter.run_start(existing.id if existing else None)
        await emitter.error("quota_exceeded", retryable=False)

    async def _block(
        self, emitter: RunEmitter, run: _Run, screened: Screened, remaining: int
    ) -> None:
        """The guard refused the question: nothing is stored and the use is not given back."""
        run.status = "input_blocked"
        existing = await self._drop_conversation(run)
        await emitter.run_start(existing.id if existing else None)
        await emitter.quota_update(remaining)
        await self._deps.screener.report(emitter, screened)
        await emitter.error("input_blocked", retryable=False)

    async def _drop_conversation(self, run: _Run) -> ConversationRecord | None:
        """Let go of the conversation lock without storing anything."""
        existing = run.conversation
        run.conversation = None
        if existing is not None:
            await self._deps.conversations.release(existing, run.opened.run_id)
        return existing

    async def _open_conversation(self, run: _Run) -> None:
        opened = run.opened
        subject = opened.caller.subject
        conversations = self._deps.conversations
        if run.conversation is None:
            run.conversation = await conversations.start_new(
                subject, opened.question, opened.run_id
            )
        await conversations.add_question(subject, run.conversation, opened.run_id, opened.question)
        run.admitted = True

    async def _answer(self, emitter: RunEmitter, run: _Run, screened: Screened) -> None:
        try:
            async with asyncio.timeout(self._deps.run_max_seconds):
                run.answer = await self._deps.pipeline.run(
                    screened.question,
                    emitter,
                    screened.history,
                    RunContext(screened.restore, screened.attachments, screened.flags),
                )
        except TimeoutError:
            logger.error(
                "run %s: stopped after %.0f s", run.opened.run_id, self._deps.run_max_seconds
            )
            await self._fail(emitter, run, "upstream_error", retryable=True)
        except BudgetExceededError as exc:
            logger.error("run %s: budget exceeded: %s", run.opened.run_id, exc)
            await self._fail(emitter, run, "budget_exceeded", retryable=False)
        except PortError as exc:
            logger.error("run %s: upstream failure: %s", run.opened.run_id, exc)
            await self._fail(emitter, run, "upstream_error", retryable=exc.retryable)
        except Exception as exc:
            # Only the type is logged: messages of unexpected errors may quote user content.
            logger.error("run %s failed: %s", run.opened.run_id, type(exc).__name__)
            await self._fail(emitter, run, "internal_error", retryable=False)

    async def _fail(
        self, emitter: RunEmitter, run: _Run, status: RunStatus, *, retryable: bool
    ) -> None:
        run.status = status
        if run.ticket is not None and status in REFUNDED_STATUSES:
            await emitter.quota_update(await self._deps.quota.refund(run.ticket))
        await emitter.error(error_code(status), retryable=retryable)

    async def _settle(self, run: _Run) -> None:
        """Whatever way the run ended: store the reply, free the conversation, log, count cost.

        Each step is guarded alone, so that a failure in one does not skip the others.
        """
        for step in (self._store_reply, self._free_conversation, self._record):
            try:
                await step(run)
            except Exception as exc:
                # The user already has the answer; a lost row must not turn it into a failure.
                name = step.__name__
                logger.error("run %s: %s failed: %s", run.opened.run_id, name, type(exc).__name__)

    async def _store_reply(self, run: _Run) -> None:
        if run.conversation is None or not run.admitted:
            return
        text = run.transcript.text
        status = message_status(run.status, bool(text))
        reply = Reply(text, status, tuple(run.transcript.citations))
        await self._deps.conversations.add_reply(
            run.opened.caller.subject, run.conversation, run.opened.run_id, reply
        )

    async def _free_conversation(self, run: _Run) -> None:
        """Always let the next run in, even if storing the reply failed."""
        if run.conversation is None:
            return
        try:
            await self._deps.conversations.release(run.conversation, run.opened.run_id)
        except Exception as exc:
            logger.error("run %s: not released: %s", run.opened.run_id, type(exc).__name__)

    async def _record_start(self, run: _Run) -> None:
        """Log the run before its first event, so that the run id the client sees already exists."""
        started = RunRecord(
            run_id=run.opened.run_id,
            subject_id=run.opened.caller.subject.id,
            status="running",
            latency_ms=0,
            tokens_in=0,
            tokens_out=0,
            created_at=run.started_at,
        )
        try:
            await self._deps.run_log.record(started)
        except Exception as exc:
            logger.error("run %s: start not logged: %s", run.opened.run_id, type(exc).__name__)

    async def _record(self, run: _Run) -> None:
        elapsed = self._deps.clock.now() - run.started_at
        search = run.answer.search if run.answer else None
        record = RunRecord(
            run_id=run.opened.run_id,
            subject_id=run.opened.caller.subject.id,
            status=run.status,
            latency_ms=int(elapsed.total_seconds() * 1000),
            tokens_in=run.usage.input_tokens,
            tokens_out=run.usage.output_tokens,
            created_at=run.started_at,
            tool_calls=len(search.tool_calls) if search else 0,
            intent=search.intent if search else None,
        )
        await self._deps.run_log.record(record)
        # Money was spent even when the run failed or was cancelled.
        cost = DailyCost(run.usage.cost_usd, run.usage.neurons)
        await self._deps.daily_cost.add(run.started_at.date(), cost)
