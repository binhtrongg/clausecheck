"""In-memory data of the mock server, and who is calling it."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, Header, Request

from contract.models import (
    RETRY_AFTER_DESCRIPTION,
    RETRY_AFTER_HEADER,
    ApiErrorCode,
    Conversation,
    Document,
    ErrorBody,
)
from contract.notice import NOTICE_VERSION

TOO_MANY_REQUESTS = 429
MOCK_RETRY_AFTER_S = 30
SESSION_COOKIE = "mock_session"
SUBJECT_HEADER = "X-Mock-User"
CONSENT_COOKIE = "mock_consent"
USER = "user"
GUEST = "guest"
# A write request carrying this Origin is refused with 403, like an Origin the real server
# does not allow. Any other Origin, or none, passes.
FORBIDDEN_ORIGIN = "https://evil.example"
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
RETENTION = {GUEST: timedelta(days=7), USER: timedelta(days=30)}


class ApiError(Exception):
    def __init__(self, status: int, code: ApiErrorCode, retry_after: int | None = None) -> None:
        super().__init__(code)
        if status == TOO_MANY_REQUESTS and retry_after is None:
            raise ValueError("a 429 must say when to retry")
        self.status = status
        self.code = code
        self.retry_after = retry_after


@dataclass
class MockState:
    conversations: dict[str, tuple[str, Conversation]] = field(default_factory=dict)
    documents: dict[str, Document] = field(default_factory=dict)
    runs: dict[str, str] = field(default_factory=dict)  # run_id -> owner
    questions_remaining: int = 20
    uploads_remaining: int = 5


def now() -> datetime:
    return datetime.now(UTC)


def seconds_until_quota_reset() -> int:
    """Whole seconds to the next 00:00 UTC, when daily quota resets; at least 1."""
    current = now()
    midnight = (current + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((midnight - current).total_seconds()))


def refuse_foreign_origin(request: Request) -> None:
    if request.method in WRITE_METHODS and request.headers.get("origin") == FORBIDDEN_ORIGIN:
        raise ApiError(403, "forbidden")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def get_state(request: Request) -> MockState:
    state = request.app.state.mock
    assert isinstance(state, MockState)  # set by create_mock_app
    return state


def error_responses(*statuses: int) -> dict[int | str, dict[str, object]]:
    retry_header = {
        RETRY_AFTER_HEADER: {
            "description": RETRY_AFTER_DESCRIPTION,
            "schema": {"type": "integer", "minimum": 1},
        }
    }
    return {
        status: {"model": ErrorBody, "headers": retry_header}
        if status == TOO_MANY_REQUESTS
        else {"model": ErrorBody}
        for status in statuses
    }


def get_subject(
    session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    forced: Annotated[str | None, Header(alias=SUBJECT_HEADER, include_in_schema=False)] = None,
) -> str:
    """The mock-only header wins over the cookie."""
    return USER if (forced or session) == USER else GUEST


def has_consent(
    accepted: Annotated[str | None, Cookie(alias=CONSENT_COOKIE)] = None,
) -> bool:
    return accepted == NOTICE_VERSION


def require_consent(accepted: Annotated[bool, Depends(has_consent)]) -> None:
    if not accepted:
        raise ApiError(403, "consent_required")


def require_user(subject: Annotated[str, Depends(get_subject)]) -> str:
    if subject != USER:
        raise ApiError(401, "unauthorized")
    return subject


State = Annotated[MockState, Depends(get_state)]
Subject = Annotated[str, Depends(get_subject)]
User = Annotated[str, Depends(require_user)]


def owned_conversation(state: MockState, subject: str, conversation_id: str) -> Conversation:
    """Someone else's conversation looks exactly like a missing one."""
    owner, conversation = state.conversations.get(conversation_id, (None, None))
    if conversation is None or owner != subject:
        raise ApiError(404, "not_found")
    return conversation
