"""What a chat run is made of: who asks, what it may use, and the state it carries."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from agent.answer import Answer, AnswerPipeline
from agent.context import Recall
from agent.timings import StageTimings
from app.auth.subject import Subject
from app.chat.screening import Screener
from app.chat.transcript import TranscriptSink
from app.conversation.service import ConversationService
from app.conversation.title import ConversationTitler
from app.quota.service import QuotaService, QuotaTicket
from app.upload.service import Attachment, UploadService
from ports.clock import Clock
from ports.conversation_repository import ConversationRecord
from ports.daily_cost import DailyCostRepository
from ports.event_sink import StreamingEventSink
from ports.llm_client import ChatMessage
from ports.run_log import RunLog, RunStatus
from ports.usage_meter import RunMeter, RunUsage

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
    # None when `auto_title` is off: a new conversation then keeps its temporary title.
    titler: ConversationTitler | None = None
    # Length of the temporary title, the start of the first (masked) question.
    title_temp_chars: int = 40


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
    recall: Recall = Recall()
    # When the question was taken in, before the history and documents were loaded.
    opened_at: datetime | None = None


@dataclass
class Run:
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
    timings: StageTimings = field(default_factory=StageTimings)
