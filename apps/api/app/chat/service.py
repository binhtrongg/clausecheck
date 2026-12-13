"""The life of one run: admit it, answer it, store it, give the use back on our failures."""

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator, Sequence
from dataclasses import asdict

from agent.context import RunContext
from agent.timings import StageTimings
from app.chat.outcome import attachment_refs, attachment_texts, error_code, message_status
from app.chat.records import finished_record, started_record
from app.chat.screening import Screened
from app.chat.state import REFUNDED_STATUSES, Caller, ChatDependencies, OpenedChat, Run
from app.chat.transcript import TranscriptSink
from app.conversation.service import Reply
from app.conversation.title import temporary_title
from app.upload.errors import DocumentNotFoundError
from app.upload.service import Attachment
from events.emitter import RunEmitter
from events.messages import GUEST_QUOTA_MESSAGE, TRUNCATED_MESSAGE
from events.schema import Event
from ports.conversation_repository import ConversationRecord
from ports.daily_cost import DailyCost
from ports.errors import BudgetExceededError, OutputTruncatedError, PortError
from ports.event_sink import StreamingEventSink
from ports.run_log import RunStatus

logger = logging.getLogger(__name__)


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
        opened_at = self._deps.clock.now()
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
        return OpenedChat(
            question,
            caller,
            run_id,
            record,
            history.messages,
            attachments,
            history.recall,
            opened_at,
        )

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
        timings = StageTimings(self._deps.clock.now, opened.opened_at)
        transcript = TranscriptSink(sink, timings)
        emitter = RunEmitter(transcript, self._deps.clock, run_id=opened.run_id)
        with self._deps.meter.run_scope() as usage:
            run = Run(opened, self._deps.clock.now(), usage, transcript, timings=timings)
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

    async def _admit_and_answer(self, emitter: RunEmitter, run: Run) -> None:
        caller = run.opened.caller
        run.ticket = await self._deps.quota.consume(caller.subject, caller.address, "questions")
        if run.ticket is None:
            # Nothing is stored for a run that was turned away.
            await self._turn_away(emitter, run)
            return
        screened = await self._deps.screener.screen(
            run.opened.question,
            run.opened.history,
            attachment_texts(run.opened.attachments),
            run.opened.recall,
        )
        if screened.blocked:
            await self._block(emitter, run, screened, run.ticket.remaining)
            return
        is_first = run.conversation is None
        await self._open_conversation(run, screened.question)
        await emitter.run_start(run.conversation.id if run.conversation else None)
        if is_first and run.conversation is not None:
            self._start_titling(emitter, run, run.conversation.id, screened.question)
        await emitter.quota_update(run.ticket.remaining)
        await self._deps.screener.report(emitter, screened)
        await self._answer(emitter, run, screened)

    async def _turn_away(self, emitter: RunEmitter, run: Run) -> None:
        run.status = "quota_exceeded"
        existing = await self._drop_conversation(run)
        await emitter.run_start(existing.id if existing else None)
        message = None
        if run.opened.caller.subject.kind == "guest":
            limit = self._deps.quota.signed_in_daily_questions
            message = GUEST_QUOTA_MESSAGE.format(limit=limit)
        await emitter.error("quota_exceeded", retryable=False, message=message)

    async def _block(
        self, emitter: RunEmitter, run: Run, screened: Screened, remaining: int
    ) -> None:
        """The guard refused the question: nothing is stored and the use is not given back."""
        run.status = "input_blocked"
        existing = await self._drop_conversation(run)
        await emitter.run_start(existing.id if existing else None)
        await emitter.quota_update(remaining)
        await self._deps.screener.report(emitter, screened)
        await emitter.error("input_blocked", retryable=False)

    async def _drop_conversation(self, run: Run) -> ConversationRecord | None:
        """Let go of the conversation lock without storing anything."""
        existing = run.conversation
        run.conversation = None
        if existing is not None:
            await self._deps.conversations.release(existing, run.opened.run_id)
        return existing

    async def _open_conversation(self, run: Run, masked_question: str) -> None:
        opened = run.opened
        subject = opened.caller.subject
        conversations = self._deps.conversations
        if run.conversation is None:
            title = temporary_title(masked_question, self._deps.title_temp_chars)
            run.conversation = await conversations.start_new(
                subject, opened.question, opened.run_id, title
            )
        await conversations.add_question(
            subject,
            run.conversation,
            opened.run_id,
            opened.question,
            attachment_refs(opened.attachments),
        )
        run.admitted = True

    def _start_titling(
        self, emitter: RunEmitter, run: Run, conversation_id: str, masked_question: str
    ) -> None:
        """Name the new conversation beside the answer; only the masked question is used."""
        titler = self._deps.titler
        if titler is None:
            return

        async def announce(title: str) -> None:
            # After the last event of the run the client reads the title from the list.
            if not run.transcript.finished:
                await emitter.title(conversation_id, title)

        subject = run.opened.caller.subject
        task = asyncio.create_task(titler.name(subject, conversation_id, masked_question, announce))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def wait_idle(self) -> None:
        """Wait for background work, such as titles, to end."""
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _answer(self, emitter: RunEmitter, run: Run, screened: Screened) -> None:
        async def give_back() -> None:
            """Small talk does not count against the daily questions; rate limits still apply."""
            if run.ticket is not None:
                ticket, run.ticket = run.ticket, None
                await emitter.quota_update(await self._deps.quota.refund(ticket))

        try:
            async with asyncio.timeout(self._deps.run_max_seconds):
                run.answer = await self._deps.pipeline.run(
                    screened.question,
                    emitter,
                    screened.history,
                    RunContext(
                        screened.restore,
                        screened.attachments,
                        screened.flags,
                        give_back,
                        screened.recall,
                        run.timings,
                    ),
                )
        except TimeoutError:
            logger.error(
                "run %s: stopped after %.0f s", run.opened.run_id, self._deps.run_max_seconds
            )
            await self._fail(emitter, run, "upstream_error", retryable=True)
        except BudgetExceededError as exc:
            logger.error("run %s: budget exceeded: %s", run.opened.run_id, exc)
            await self._fail(emitter, run, "budget_exceeded", retryable=False)
        except OutputTruncatedError as exc:
            logger.error("run %s: %s", run.opened.run_id, exc)
            await self._fail(
                emitter, run, "upstream_error", retryable=True, message=TRUNCATED_MESSAGE
            )
        except PortError as exc:
            logger.error("run %s: upstream failure: %s", run.opened.run_id, exc)
            await self._fail(emitter, run, "upstream_error", retryable=exc.retryable)
        except Exception as exc:
            # Only the type is logged: messages of unexpected errors may quote user content.
            logger.error("run %s failed: %s", run.opened.run_id, type(exc).__name__)
            await self._fail(emitter, run, "internal_error", retryable=False)

    async def _fail(
        self,
        emitter: RunEmitter,
        run: Run,
        status: RunStatus,
        *,
        retryable: bool,
        message: str | None = None,
    ) -> None:
        run.status = status
        if run.ticket is not None and status in REFUNDED_STATUSES:
            await emitter.quota_update(await self._deps.quota.refund(run.ticket))
        await emitter.error(error_code(status), retryable=retryable, message=message)

    async def _settle(self, run: Run) -> None:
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

    async def _store_reply(self, run: Run) -> None:
        if run.conversation is None or not run.admitted:
            return
        text = run.transcript.text
        status = message_status(run.status, bool(text))
        found = tuple(run.transcript.article_ids)
        reply = Reply(text, status, tuple(run.transcript.citations), found)
        await self._deps.conversations.add_reply(
            run.opened.caller.subject, run.conversation, run.opened.run_id, reply
        )

    async def _free_conversation(self, run: Run) -> None:
        """Always let the next run in, even if storing the reply failed."""
        if run.conversation is None:
            return
        try:
            await self._deps.conversations.release(run.conversation, run.opened.run_id)
        except Exception as exc:
            logger.error("run %s: not released: %s", run.opened.run_id, type(exc).__name__)

    async def _record_start(self, run: Run) -> None:
        """Log the run before its first event, so that the run id the client sees already exists."""
        try:
            await self._deps.run_log.record(started_record(run))
        except Exception as exc:
            logger.error("run %s: start not logged: %s", run.opened.run_id, type(exc).__name__)

    async def _record(self, run: Run) -> None:
        elapsed = self._deps.clock.now() - run.started_at
        timings = run.timings.report()
        # Numbers only: durations of the stages, for comparing runs later.
        logger.info("run %s timings: %s", run.opened.run_id, asdict(timings))
        latency_ms = int(elapsed.total_seconds() * 1000)
        await self._deps.run_log.record(finished_record(run, latency_ms, timings))
        # Money was spent even when the run failed or was cancelled.
        await self._deps.daily_cost.add(run.started_at.date(), DailyCost.of(run.usage))
