"""A run is logged when it starts, so the run id a client sees already exists."""

import asyncio

import pytest

from adapters.fakes.activity import InMemoryRunLog
from app.composition.container import Container
from app.config import Settings
from tests.consent_support import accept_notice
from tests.http_support import chat_app, client_for


async def test_a_run_is_logged_as_running_and_can_be_rated_before_it_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = asyncio.Event()
    reached = asyncio.Event()
    app = chat_app(monkeypatch, gate, reached)
    container: Container = app.state.container
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    async with client_for(app) as client:
        await accept_notice(client)  # one guest cookie, kept for the next requests
        running = asyncio.create_task(client.post("/api/chat", json={"question": "hỏi"}))
        async with asyncio.timeout(2):
            await reached.wait()
        (logged,) = run_log.runs.values()
        assert (logged.status, logged.subject_id.startswith("g_")) == ("running", True)
        early = await client.post("/api/feedback", json={"run_id": logged.run_id, "value": "up"})
        assert early.status_code == 204  # not 404: the run exists from its first event
        gate.set()
        await running
    (finished,) = run_log.runs.values()
    assert (finished.run_id, finished.status) == (logged.run_id, "completed")


async def test_a_run_turned_away_for_quota_is_logged_once_with_its_final_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch)
    container: Container = app.state.container
    run_log = container.repositories.run_log
    assert isinstance(run_log, InMemoryRunLog)
    async with client_for(app) as client:
        await accept_notice(client)
        allowed = Settings().guest_cookie_daily_limit
        for _ in range(allowed + 1):
            await client.post("/api/chat", json={"question": "hỏi"})
    statuses = sorted(run.status for run in run_log.runs.values())
    assert statuses == ["completed"] * allowed + ["quota_exceeded"]
