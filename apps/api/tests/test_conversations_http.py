"""The conversation endpoints over HTTP, as the contract describes them."""

import asyncio
from collections.abc import Sequence

import httpx
import pytest
from fastapi import FastAPI

from agent.answer import Answer
from app.composition.container import Container
from app.config import Settings
from app.main import create_app
from contract.models import Conversation, ConversationList
from events.emitter import RunEmitter
from events.schema import CitationBlock, TextBlock, TextDelta, Usage
from ports.llm_client import ChatMessage

SECRET = "s" * 40


def _app(
    monkeypatch: pytest.MonkeyPatch,
    gate: asyncio.Event | None = None,
    reached: asyncio.Event | None = None,
) -> FastAPI:
    app = create_app(Settings.model_validate({"jwt_secret": SECRET, "cookie_secure": False}))
    container: Container = app.state.container

    async def answer(
        question: str, emitter: RunEmitter, history: Sequence[ChatMessage] = ()
    ) -> Answer:
        await emitter.run_start()
        if gate is not None and not gate.is_set():
            if reached is not None:
                reached.set()
            await gate.wait()
        async with emitter.block(TextBlock()) as block_id:
            await emitter.delta(block_id, TextDelta(text=f"đáp: {question}"))
        async with emitter.block(CitationBlock(law_id="lao-dong-2019", article_no=25)):
            pass
        await emitter.run_stop(Usage(input_tokens=1, output_tokens=1))
        return Answer("đáp", (), (), Usage(input_tokens=1, output_tokens=1), 1)

    monkeypatch.setattr(container.pipeline, "run", answer)
    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _ask(client: httpx.AsyncClient, question: str, conversation_id: str | None = None) -> str:
    reply = await client.post(
        "/api/chat", json={"question": question, "conversation_id": conversation_id}
    )
    assert reply.status_code == 200
    ids = [
        line.split('"conversation_id":"')[1].split('"')[0]
        for line in reply.text.splitlines()
        if '"run_start"' in line
    ]
    return ids[0]


async def test_a_conversation_is_listed_read_and_deleted(monkeypatch: pytest.MonkeyPatch) -> None:
    async with _client(_app(monkeypatch)) as client:
        conversation_id = await _ask(client, "Thử việc tối đa bao lâu?")
        listed = ConversationList.model_validate((await client.get("/api/conversations")).json())
        assert [(c.id, c.preview) for c in listed.items] == [
            (conversation_id, "Thử việc tối đa bao lâu?")
        ]
        detail = Conversation.model_validate(
            (await client.get(f"/api/conversations/{conversation_id}")).json()
        )
        assert [(m.role, m.status) for m in detail.messages] == [
            ("user", "complete"),
            ("assistant", "complete"),
        ]
        assert [c.article_no for c in detail.messages[1].citations] == [25]
        assert detail.running is False
        assert (await client.delete(f"/api/conversations/{conversation_id}")).status_code == 204
        gone = await client.get(f"/api/conversations/{conversation_id}")
    assert (gone.status_code, gone.json()["code"]) == (404, "not_found")


async def test_the_list_is_paged_newest_first(monkeypatch: pytest.MonkeyPatch) -> None:
    async with _client(_app(monkeypatch)) as client:
        ids = [await _ask(client, f"câu {n}") for n in range(3)]
        first = ConversationList.model_validate(
            (await client.get("/api/conversations?limit=2")).json()
        )
        assert first.next_cursor is not None
        rest = ConversationList.model_validate(
            (await client.get(f"/api/conversations?limit=2&cursor={first.next_cursor}")).json()
        )
        bad = await client.get("/api/conversations?cursor=nope")
        too_big = await client.get("/api/conversations?limit=1000")
    assert [c.id for c in (*first.items, *rest.items)] == list(reversed(ids))
    assert rest.next_cursor is None
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_request")
    assert too_big.status_code == 422


async def test_another_caller_gets_404_for_read_delete_and_chat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _app(monkeypatch)
    async with _client(app) as owner, _client(app) as stranger:
        conversation_id = await _ask(owner, "câu hỏi")
        path = f"/api/conversations/{conversation_id}"
        replies = [
            await stranger.get(path),
            await stranger.delete(path),
            await stranger.post(
                "/api/chat", json={"question": "x", "conversation_id": conversation_id}
            ),
        ]
        assert [(r.status_code, r.json()["code"]) for r in replies] == [(404, "not_found")] * 3
        assert (await stranger.get("/api/conversations")).json()["items"] == []
        assert (await owner.get(path)).status_code == 200


async def test_a_busy_conversation_answers_409_to_chat_and_delete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = asyncio.Event()
    reached = asyncio.Event()
    app = _app(monkeypatch, gate, reached)
    async with _client(app) as client:
        gate.set()
        conversation_id = await _ask(client, "câu một")
        gate.clear()
        running = asyncio.create_task(_ask(client, "câu hai", conversation_id))
        path = f"/api/conversations/{conversation_id}"
        async with asyncio.timeout(2):
            await reached.wait()
        assert (await client.get(path)).json()["running"] is True
        busy_chat = await client.post(
            "/api/chat", json={"question": "câu ba", "conversation_id": conversation_id}
        )
        busy_delete = await client.delete(path)
        assert [(r.status_code, r.json()["code"]) for r in (busy_chat, busy_delete)] == [
            (409, "conversation_busy")
        ] * 2
        gate.set()
        await running
        assert (await client.delete(path)).status_code == 204


async def test_a_guest_cannot_see_a_user_conversation_and_logout_hides_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = _app(monkeypatch)
    async with _client(app) as client:
        started = await client.get("/api/auth/google/login")
        await client.get(started.headers["location"])  # signed in as the fake user
        conversation_id = await _ask(client, "của người dùng")
        await client.post("/api/auth/logout")
        as_guest = await client.get(f"/api/conversations/{conversation_id}")
    assert as_guest.status_code == 404
