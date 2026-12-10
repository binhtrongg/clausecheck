"""A reply cut at the output limit is said so, can be retried and costs the caller no use."""

import pytest

from app.composition import build_container
from app.config import Settings
from events.messages import TRUNCATED_MESSAGE
from events.schema import ErrorEvent, QuotaUpdate
from ports.errors import OutputTruncatedError
from tests.slice.support import ask, chat_for, quota_service


async def test_the_user_is_told_in_vietnamese_and_can_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = build_container(Settings())

    async def cut(*_: object) -> None:
        raise OutputTruncatedError("cut")

    monkeypatch.setattr(container.pipeline, "run", cut)
    events = await ask(chat_for(container, quota_service(3)))
    (error,) = (e for e in events if isinstance(e, ErrorEvent))
    assert (error.code, error.retryable, error.message) == (
        "upstream_error",
        True,
        TRUNCATED_MESSAGE,
    )
    assert [e.remaining for e in events if isinstance(e, QuotaUpdate)] == [2, 3]
