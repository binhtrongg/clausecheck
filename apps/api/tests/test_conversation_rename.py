"""PATCH /api/conversations/{id}: only the owner, 1 to 80 characters, trimmed, no control codes."""

import pytest

from contract.models import ConversationSummary
from tests.http_support import ask_over_http, chat_app, client_for


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("  Thử việc  ", "Thử việc"),
        ("Hợp đồng\nlao động\x00", "Hợp đồnglao động"),
        ("a" * 80, "a" * 80),
    ],
)
async def test_the_owner_renames_and_the_title_is_cleaned(
    monkeypatch: pytest.MonkeyPatch, typed: str, stored: str
) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        conversation_id = await ask_over_http(client, "câu hỏi")
        reply = await client.patch(f"/api/conversations/{conversation_id}", json={"title": typed})
        assert reply.status_code == 200
        assert ConversationSummary.model_validate(reply.json()).title == stored
        read = (await client.get(f"/api/conversations/{conversation_id}")).json()
    assert read["title"] == stored


@pytest.mark.parametrize("typed", ["", "   ", "\n\t", "a" * 81])
async def test_an_empty_or_too_long_title_is_refused(
    monkeypatch: pytest.MonkeyPatch, typed: str
) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        conversation_id = await ask_over_http(client, "câu hỏi")
        reply = await client.patch(f"/api/conversations/{conversation_id}", json={"title": typed})
        read = (await client.get(f"/api/conversations/{conversation_id}")).json()
    assert (reply.status_code, reply.json()["code"]) == (422, "invalid_request")
    assert read["title"] == "câu hỏi"


async def test_someone_else_or_a_missing_conversation_gets_404_and_nothing_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch)
    async with client_for(app) as owner, client_for(app) as stranger:
        conversation_id = await ask_over_http(owner, "câu hỏi")
        theirs = await stranger.patch(
            f"/api/conversations/{conversation_id}", json={"title": "Của tôi"}
        )
        missing = await owner.patch("/api/conversations/nope", json={"title": "x"})
        read = (await owner.get(f"/api/conversations/{conversation_id}")).json()
    codes = [(r.status_code, r.json()["code"]) for r in (theirs, missing)]
    assert codes == [(404, "not_found")] * 2
    assert read["title"] == "câu hỏi"


async def test_a_rename_from_another_origin_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    async with client_for(chat_app(monkeypatch)) as client:
        conversation_id = await ask_over_http(client, "câu hỏi")
        reply = await client.patch(
            f"/api/conversations/{conversation_id}",
            json={"title": "x"},
            headers={"Origin": "https://other.example"},
        )
    assert reply.status_code == 403
