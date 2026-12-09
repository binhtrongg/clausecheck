"""How a run's end maps to what is stored and what the client is told."""

from collections.abc import Sequence

from agent.attachments import AttachmentText
from app.upload.service import Attachment
from events.schema import ErrorCode
from ports.conversation_repository import MessageStatus
from ports.run_log import RunStatus


def attachment_texts(attachments: Sequence[Attachment]) -> tuple[AttachmentText, ...]:
    """Numbered from 1, in the order the client sent them."""
    return tuple(AttachmentText(n, a.pages) for n, a in enumerate(attachments, start=1))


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
