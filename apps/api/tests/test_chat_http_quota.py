"""Over HTTP: chat knows the caller, /api/me shows the uses left, and spending survives restarts."""

import httpx
import pytest
from fastapi import FastAPI
from pydantic import TypeAdapter

from app.composition.container import Container
from app.config import Settings
from app.main import create_app
from events.messages import GUEST_QUOTA_MESSAGE
from events.schema import ErrorEvent, Event, QuotaUpdate
from ports.daily_cost import DailyCost
from ports.errors import BudgetExceededError
from tests.consent_support import accept_notice

SECRET = "s" * 40


def _app(**overrides: object) -> FastAPI:
    base: dict[str, object] = {
        "jwt_secret": SECRET,
        "cookie_secure": False,
        "guest_cookie_daily_limit": 2,
    }
    return create_app(Settings.model_validate(base | overrides))


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _events(text: str) -> list[Event]:
    adapter: TypeAdapter[Event] = TypeAdapter(Event)
    return [
        adapter.validate_json(line.removeprefix("data: "))
        for line in text.splitlines()
        if line.startswith("data: ")
    ]


async def test_chat_counts_a_guests_question_and_refunds_a_failed_run() -> None:
    async with _client(_app()) as client:
        await accept_notice(client)
        reply = await client.post("/api/chat", json={"question": "hỏi"})
        updates = [e.remaining for e in _events(reply.text) if isinstance(e, QuotaUpdate)]
        # The default configuration has no index, so the run fails on our side: it is refunded.
        assert updates == [1, 2]
        me = (await client.get("/api/me")).json()
    assert me["quota"]["questions_remaining"] == 2


async def test_a_guest_with_no_uses_is_told_so_in_the_stream() -> None:
    async with _client(_app(guest_cookie_daily_limit=0)) as client:
        await accept_notice(client)
        reply = await client.post("/api/chat", json={"question": "hỏi"})
        me = (await client.get("/api/me")).json()
    events = _events(reply.text)
    assert reply.status_code == 200
    assert [e.type for e in events] == ["run_start", "error"]
    assert isinstance(events[-1], ErrorEvent) and events[-1].code == "quota_exceeded"
    assert me["quota"]["questions_remaining"] == 0
    # The guest is told what signing in gives, from the configured limit.
    assert events[-1].message == GUEST_QUOTA_MESSAGE.format(limit=Settings().user_daily_questions)
    assert "10" in events[-1].message


async def test_a_restart_resumes_the_days_spending_so_the_cap_still_holds() -> None:
    app = _app(max_daily_usd=1.0)
    container: Container = app.state.container
    today = container.clock.now().date()
    await container.repositories.daily_cost.add(today, DailyCost(usd=1.0, neurons=0.0))
    container.meter.check(usd=0.5)  # before the restore the process knows nothing of it
    async with app.router.lifespan_context(app):
        with pytest.raises(BudgetExceededError):
            container.meter.check(usd=0.5)
