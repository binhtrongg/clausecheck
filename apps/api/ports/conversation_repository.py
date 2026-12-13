"""ConversationRepository port: stored conversations and the one-run-at-a-time lock."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from ports.document_repository import AttachmentKind
from ports.errors import PortError

MessageRole = Literal["user", "assistant"]
MessageStatus = Literal["complete", "partial", "cancelled", "error"]


class InvalidCursorError(PortError):
    """The paging cursor does not name a conversation of this subject."""


@dataclass(frozen=True)
class CitationRef:
    law_id: str
    article_no: int
    clause_no: str | None = None


@dataclass(frozen=True)
class AttachmentRef:
    """What a question was sent with: a copy of the document's facts, never its content.

    The document row is deleted when it expires, so the message keeps its own copy.
    """

    doc_id: str
    # None when the document had no name recorded.
    name: str | None
    kind: AttachmentKind | None
    size_bytes: int | None
    expires_at: datetime


@dataclass(frozen=True)
class MessageRecord:
    id: str
    conversation_id: str
    run_id: str
    role: MessageRole
    content: str
    status: MessageStatus
    created_at: datetime
    citations: tuple[CitationRef, ...] = ()
    # Numbers of the articles the run's searches found, cited or not.
    article_ids: tuple[int, ...] = ()
    # Only on a user's message.
    attachments: tuple[AttachmentRef, ...] = ()


@dataclass(frozen=True)
class ConversationRecord:
    id: str
    subject_id: str
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    # The start of the first question, shown in lists.
    preview: str = ""
    # Shown in lists: a short form of the first question, replaced by a generated one.
    title: str = ""
    # Set once the owner renames it by hand; a generated title never overwrites it.
    title_locked: bool = False
    active_run_id: str | None = None
    # The lock lapses by itself at this time, so a run that vanished cannot block for ever.
    locked_until: datetime | None = None


@dataclass(frozen=True)
class ConversationPage:
    items: tuple[ConversationRecord, ...]
    next_cursor: str | None


class ConversationRepository(Protocol):
    async def create(self, conversation: ConversationRecord) -> None: ...

    async def get(self, conversation_id: str, subject_id: str) -> ConversationRecord | None:
        """None for a missing conversation and for someone else's."""
        ...

    async def list_for(
        self, subject_id: str, limit: int, cursor: str | None = None
    ) -> ConversationPage:
        """Most recently updated first."""
        ...

    async def add_message(self, message: MessageRecord, expires_at: datetime) -> None:
        """Store it and move the conversation's updated and expiry times."""
        ...

    async def messages(self, conversation_id: str) -> Sequence[MessageRecord]:
        """In the order they were added."""
        ...

    async def claim(
        self, conversation_id: str, run_id: str, now: datetime, until: datetime
    ) -> bool:
        """Take the run lock until `until`; False if another run holds it and it has not lapsed."""
        ...

    async def set_generated_title(self, conversation_id: str, title: str) -> bool:
        """Replace the title unless the owner has set one; False if that or it is missing."""
        ...

    async def rename(self, conversation_id: str, subject_id: str, title: str) -> bool:
        """The owner's title, which locks it; False if missing or someone else's."""
        ...

    async def release(self, conversation_id: str, run_id: str) -> None: ...

    async def release_all(self) -> None:
        """Drop every lock, at startup."""
        ...

    async def delete(self, conversation_id: str, subject_id: str, now: datetime) -> bool:
        """False if it is missing, someone else's, or has a run whose lock has not lapsed."""
        ...

    async def delete_expired(self, now: datetime) -> int: ...
