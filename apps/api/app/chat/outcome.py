"""How a run's end maps to what is stored and what the client is told."""

from collections.abc import Sequence

from agent.attachments import AttachmentText
from app.upload.service import Attachment
from events.schema import ErrorCode
from ports.conversation_repository import AttachmentRef, MessageStatus
from ports.run_log import RunStatus


def attachment_texts(attachments: Sequence[Attachment]) -> tuple[AttachmentText, ...]:
    """Numbered from 1, in the order the client sent them."""
    return tuple(AttachmentText(n, a.pages) for n, a in enumerate(attachments, start=1))


def attachment_refs(attachments: Sequence[Attachment]) -> tuple[AttachmentRef, ...]:
    """The facts a stored question keeps about its files; a file without a name stays unnamed."""
    return tuple(
        AttachmentRef(a.doc_id, a.filename or None, a.kind, a.size_bytes, a.expires_at)
        for a in attachments
    )


def message_status(status: RunStatus, has_text: bool) -> MessageStatus:
    if status == "completed":
        return "complete"
    if status == "cancelled":
        return "cancelled"
    return "partial" if has_text else "error"


def error_code(status: RunStatus) -> ErrorCode:
    codes: dict[RunStatus, ErrorCode] = {
        "budget_exceeded": "budget_exceeded",
        "upstream_error": "upstream_error",
        "internal_error": "internal_error",
        "quota_exceeded": "quota_exceeded",
        "input_blocked": "input_blocked",
    }
    return codes[status]
