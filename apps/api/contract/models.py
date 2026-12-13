"""Request and response bodies of the API (docs/BACKEND.md section 4)."""

import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

MAX_QUESTION_CHARS = 4000
MAX_DOCUMENTS = 5
MAX_FEEDBACK_NOTE_CHARS = 500

CheckResult = Literal["ok", "failed", "timeout"]


class Alive(BaseModel):
    """GET /health: the process is running. Nothing else is checked."""

    status: Literal["ok"]


class Ready(BaseModel):
    """GET /health/ready: 200 when every dependency answered, else 503 with the same body."""

    status: Literal["ok", "unavailable"]
    # One entry per dependency (postgres, qdrant), never the LLM or any paid service.
    checks: dict[str, CheckResult]


RETRY_AFTER_HEADER = "Retry-After"
# Every 429 carries this header: whole seconds after which the same request may succeed.
RETRY_AFTER_DESCRIPTION = "Seconds to wait before trying again"

ApiErrorCode = Literal[
    "invalid_request",
    "unauthorized",
    "forbidden",
    "not_found",
    "conversation_busy",
    "document_not_ready",
    "attachments_too_large",
    "payload_too_large",
    "unsupported_file",
    "input_blocked",
    "rate_limited",
    "quota_exceeded",
    "consent_required",
    "internal_error",
]


class ErrorBody(BaseModel):
    code: ApiErrorCode
    request_id: str


class Quota(BaseModel):
    questions_remaining: int = Field(ge=0)
    uploads_remaining: int = Field(ge=0)


class DataNotice(BaseModel):
    version: str
    text: str
    policy_url: str


class ConsentStatus(BaseModel):
    notice: DataNotice
    # Whether this caller accepted this version; POST /api/chat and /api/upload need it.
    accepted: bool


class ConsentRequest(BaseModel):
    # The version that was shown; any other than the current one is refused with 409.
    notice_version: str


class Me(BaseModel):
    kind: Literal["guest", "user"]
    email: str | None
    name: str | None
    quota: Quota
    consent: ConsentStatus


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    law_id: str | None = None
    conversation_id: str | None = None
    document_ids: list[str] = Field(default_factory=list, max_length=MAX_DOCUMENTS)


DocStatus = Literal["pending", "ready", "failed"]
DocErrorCode = Literal["unsupported_file", "input_blocked", "ocr_failed", "internal_error"]


class Document(BaseModel):
    doc_id: str
    filename: str
    status: DocStatus
    pages: int | None
    pages_done: int
    error_code: DocErrorCode | None
    expires_at: datetime


class FeedbackRequest(BaseModel):
    run_id: str
    value: Literal["up", "down"]
    # Optional, short, free text. Never logged.
    note: str | None = Field(default=None, max_length=MAX_FEEDBACK_NOTE_CHARS)


MAX_TITLE_CHARS = 80


def _plain_title(value: object) -> object:
    """Trim a typed title and drop control characters before the length is checked."""
    if not isinstance(value, str):
        return value
    return "".join(ch for ch in value if not unicodedata.category(ch).startswith("C")).strip()


class ConversationSummary(BaseModel):
    id: str
    # Shown in lists: the start of the first question at first, then a generated name, or
    # the one the owner typed.
    title: str
    preview: str  # the start of the first question
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class RenameConversationRequest(BaseModel):
    title: Annotated[
        str, BeforeValidator(_plain_title), Field(min_length=1, max_length=MAX_TITLE_CHARS)
    ]


class ConversationList(BaseModel):
    items: list[ConversationSummary]
    next_cursor: str | None  # opaque; None on the last page


class Citation(BaseModel):
    """A reference only; the text is read from the laws endpoint."""

    law_id: str
    article_no: int
    clause_no: str | None


AttachmentKind = Literal["image", "pdf"]
AttachmentStatus = Literal["available", "expired"]


class MessageAttachment(BaseModel):
    """A file sent with a question: its facts only, never its content, text or location."""

    # The document id; once the file has expired it names nothing any more.
    id: str
    # The name the user gave it, cleaned (no control characters, at most 120 characters). Null
    # when none was recorded. It may hold personal data: it is shown to the owner only.
    name: str | None
    # Null for files uploaded before the kind and size were kept.
    kind: AttachmentKind | None
    size_bytes: int | None
    # expired: the file's 24 hours are over and it has been (or is being) removed.
    status: AttachmentStatus


class Message(BaseModel):
    id: str
    run_id: str
    role: Literal["user", "assistant"]
    content: str
    # partial: the run failed after some text; error: it failed before any.
    status: Literal["complete", "partial", "cancelled", "error"]
    citations: list[Citation]
    # The rating the caller gave this answer's run (same values as POST /api/feedback), or null.
    # Always null on user messages.
    feedback: Literal["up", "down"] | None
    created_at: datetime
    # Only a user's message has any; an empty list otherwise.
    attachments: list[MessageAttachment] = Field(default_factory=list)


class Conversation(ConversationSummary):
    running: bool
    messages: list[Message]


class Point(BaseModel):
    letter: str
    text: str


class Clause(BaseModel):
    clause_no: str
    text: str
    points: list[Point]


class Article(BaseModel):
    law_id: str
    article_no: int
    title: str
    chapter: str
    section: str | None
    text: str
    clauses: list[Clause]
