"""Only the owner of a run can rate it; a new rating replaces the old; the note is kept short."""

import logging

import httpx
import pytest

from app.composition.container import Container
from contract.models import MAX_FEEDBACK_NOTE_CHARS
from tests.consent_support import accept_notice
from tests.http_support import chat_app, client_for

RUN_ID_MARKER = '"run_id":"'
PRIVATE_NOTE = "ghi chú riêng tư về công ty của tôi"


async def _chat(client: httpx.AsyncClient, question: str = "câu hỏi") -> str:
    await accept_notice(client)
    reply = await client.post("/api/chat", json={"question": question})
    assert reply.status_code == 200
    return reply.text.split(RUN_ID_MARKER)[1].split('"')[0]


async def test_the_owner_rates_a_run_and_a_new_rating_replaces_the_old(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch)
    container: Container = app.state.container
    async with client_for(app) as client:
        run_id = await _chat(client)
        up = await client.post("/api/feedback", json={"run_id": run_id, "value": "up"})
        down = await client.post(
            "/api/feedback", json={"run_id": run_id, "value": "down", "note": "sai điều luật"}
        )
    assert (up.status_code, down.status_code) == (204, 204)
    stored = await container.repositories.feedback.get(run_id)
    assert stored is not None
    assert (stored.value, stored.note) == ("down", "sai điều luật")
    run = await container.repositories.run_log.get(run_id)
    assert run is not None and stored.subject_id == run.subject_id


async def test_a_signed_in_user_can_rate_too(monkeypatch: pytest.MonkeyPatch) -> None:
    app = chat_app(monkeypatch)
    container: Container = app.state.container
    async with client_for(app) as client:
        started = await client.get("/api/auth/google/login")
        await client.get(started.headers["location"])
        run_id = await _chat(client)
        reply = await client.post("/api/feedback", json={"run_id": run_id, "value": "up"})
    stored = await container.repositories.feedback.get(run_id)
    assert (
        reply.status_code == 204 and stored is not None and not stored.subject_id.startswith("g_")
    )


async def test_someone_elses_or_an_unknown_run_is_404_and_stores_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch)
    container: Container = app.state.container
    async with client_for(app) as owner, client_for(app) as stranger:
        run_id = await _chat(owner)
        replies = [
            await stranger.post("/api/feedback", json={"run_id": run_id, "value": "down"}),
            await owner.post("/api/feedback", json={"run_id": "r_missing", "value": "down"}),
        ]
    assert [(r.status_code, r.json()["code"]) for r in replies] == [(404, "not_found")] * 2
    assert await container.repositories.feedback.get(run_id) is None


@pytest.mark.parametrize(
    "body",
    [
        {"run_id": "r1", "value": "meh"},
        {"run_id": "r1"},
        {"value": "up"},
        {"run_id": "r1", "value": "up", "note": "x" * (MAX_FEEDBACK_NOTE_CHARS + 1)},
    ],
)
async def test_a_malformed_rating_is_422(
    body: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        reply = await client.post("/api/feedback", json=body)
    assert (reply.status_code, reply.json()["code"]) == (422, "invalid_request")


async def test_a_note_at_the_limit_is_accepted_and_never_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    async with client_for(chat_app(monkeypatch)) as client:
        run_id = await _chat(client)
        full = await client.post(
            "/api/feedback",
            json={"run_id": run_id, "value": "up", "note": "x" * MAX_FEEDBACK_NOTE_CHARS},
        )
        private = await client.post(
            "/api/feedback", json={"run_id": run_id, "value": "up", "note": PRIVATE_NOTE}
        )
    assert (full.status_code, private.status_code) == (204, 204)
    assert PRIVATE_NOTE not in caplog.text


async def test_a_write_from_another_origin_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        reply = await client.post(
            "/api/feedback",
            json={"run_id": "r1", "value": "up"},
            headers={"Origin": "https://evil.example"},
        )
    assert (reply.status_code, reply.json()["code"]) == (403, "forbidden")
