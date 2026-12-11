"""The conversation endpoints over HTTP, as the contract describes them."""

import asyncio

import pytest

from contract.models import Conversation, ConversationList
from tests.consent_support import accept_notice
from tests.http_support import ask_over_http, chat_app, client_for


async def test_a_conversation_is_listed_read_and_deleted(monkeypatch: pytest.MonkeyPatch) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        conversation_id = await ask_over_http(client, "Thử việc tối đa bao lâu?")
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
    async with client_for(chat_app(monkeypatch)) as client:
        ids = [await ask_over_http(client, f"câu {n}") for n in range(3)]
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
    app = chat_app(monkeypatch)
    async with client_for(app) as owner, client_for(app) as stranger:
        conversation_id = await ask_over_http(owner, "câu hỏi")
        await accept_notice(stranger)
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
    app = chat_app(monkeypatch, gate, reached)
    async with client_for(app) as client:
        gate.set()
        conversation_id = await ask_over_http(client, "câu một")
        gate.clear()
        running = asyncio.create_task(ask_over_http(client, "câu hai", conversation_id))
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
    app = chat_app(monkeypatch)
    async with client_for(app) as client:
        started = await client.get("/api/auth/google/login")
        await client.get(started.headers["location"])  # signed in as the fake user
        conversation_id = await ask_over_http(client, "của người dùng")
        await client.post("/api/auth/logout")
        as_guest = await client.get(f"/api/conversations/{conversation_id}")
    assert as_guest.status_code == 404
