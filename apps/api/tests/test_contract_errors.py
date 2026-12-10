"""Error scenarios of the mock server and the feedback field of a message."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest

from contract.export import openapi_document
from contract.mock.app import create_mock_app
from contract.mock.state import FORBIDDEN_ORIGIN
from contract.models import Conversation, ErrorBody
from tests.consent_support import accept_notice

PDF = ("hop-dong.pdf", b"%PDF-", "application/pdf")
SIGNED_IN = {"X-Mock-User": "user"}
WRITE_ENDPOINTS = [
    ("POST", "/api/chat"),
    ("POST", "/api/upload"),
    ("POST", "/api/feedback"),
    ("POST", "/api/auth/logout"),
    ("DELETE", "/api/conversations/{conversation_id}"),
]


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_mock_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        await accept_notice(http)
        yield http


async def _answer(client: httpx.AsyncClient) -> tuple[str, str]:
    """Ask once; returns (conversation_id, run_id)."""
    response = await client.post("/api/chat", json={"question": "mock:answer"})
    start = json.loads(response.text.split("data: ")[1].splitlines()[0])
    return start["conversation_id"], start["run_id"]


def test_every_write_endpoint_declares_403() -> None:
    paths = json.loads(json.dumps(openapi_document()))["paths"]
    for method, path in WRITE_ENDPOINTS:
        assert "403" in paths[path][method.lower()]["responses"], (method, path)


async def test_a_write_with_a_foreign_origin_is_403_and_a_read_is_not(
    client: httpx.AsyncClient,
) -> None:
    headers = {"Origin": FORBIDDEN_ORIGIN}
    refused = await client.post("/api/chat", json={"question": "mock:answer"}, headers=headers)
    assert refused.status_code == 403
    assert ErrorBody.model_validate(refused.json()).code == "forbidden"
    assert (await client.get("/api/me", headers=headers)).status_code == 200
    allowed = {"Origin": "http://localhost:5173"}
    assert (await client.post("/api/auth/logout", headers=allowed)).status_code == 204


async def test_feedback_for_a_run_that_is_not_yours_or_does_not_exist_is_404(
    client: httpx.AsyncClient,
) -> None:
    _, run_id = await _answer(client)
    body = {"run_id": run_id, "value": "up"}
    other = await client.post("/api/feedback", json=body, headers=SIGNED_IN)
    missing = await client.post("/api/feedback", json={"run_id": "r_none", "value": "up"})
    for reply in (other, missing):
        assert reply.status_code == 404
        assert ErrorBody.model_validate(reply.json()).code == "not_found"


async def test_a_message_shows_the_rating_after_the_conversation_is_reopened(
    client: httpx.AsyncClient,
) -> None:
    conversation_id, run_id = await _answer(client)
    before = Conversation.model_validate(
        (await client.get(f"/api/conversations/{conversation_id}")).json()
    )
    assert [m.feedback for m in before.messages] == [None, None]
    assert (
        await client.post("/api/feedback", json={"run_id": run_id, "value": "down"})
    ).status_code == 204
    after = Conversation.model_validate(
        (await client.get(f"/api/conversations/{conversation_id}")).json()
    )
    assert [(m.role, m.feedback) for m in after.messages] == [("user", None), ("assistant", "down")]
    await client.post("/api/feedback", json={"run_id": run_id, "value": "up"})  # replaces it
    again = Conversation.model_validate(
        (await client.get(f"/api/conversations/{conversation_id}")).json()
    )
    assert again.messages[1].feedback == "up"


async def test_upload_refuses_a_wrong_type_with_415_and_a_big_file_with_413(
    client: httpx.AsyncClient,
) -> None:
    text = await client.post(
        "/api/upload", files={"file": ("a.txt", b"x", "text/plain")}, headers=SIGNED_IN
    )
    big = await client.post(
        "/api/upload",
        files={"file": ("toolarge.pdf", b"%PDF-", "application/pdf")},
        headers=SIGNED_IN,
    )
    assert (text.status_code, ErrorBody.model_validate(text.json()).code) == (
        415,
        "unsupported_file",
    )
    assert (big.status_code, ErrorBody.model_validate(big.json()).code) == (
        413,
        "payload_too_large",
    )
    assert (await client.post("/api/upload", files={"file": PDF})).status_code == 401


async def test_a_spent_upload_quota_is_a_429_whose_retry_after_is_the_time_to_the_reset(
    client: httpx.AsyncClient,
) -> None:
    for _ in range(5):
        assert (
            await client.post("/api/upload", files={"file": PDF}, headers=SIGNED_IN)
        ).status_code == 202
    spent = await client.post("/api/upload", files={"file": PDF}, headers=SIGNED_IN)
    assert spent.status_code == 429
    assert ErrorBody.model_validate(spent.json()).code == "quota_exceeded"
    seconds = int(spent.headers["retry-after"])
    assert 1 <= seconds <= 24 * 3600


async def test_attachments_over_the_token_ceiling_are_a_422_with_their_own_code(
    client: httpx.AsyncClient,
) -> None:
    file = {"file": ("huge-hop-dong.pdf", b"%PDF-", "application/pdf")}
    document = (await client.post("/api/upload", files=file, headers=SIGNED_IN)).json()
    for _ in range(2):  # the second status poll makes it ready
        await client.get(f"/api/docs/{document['doc_id']}", headers=SIGNED_IN)
    reply = await client.post(
        "/api/chat",
        json={"question": "hỏi", "document_ids": [document["doc_id"]]},
        headers=SIGNED_IN,
    )
    assert reply.status_code == 422
    assert ErrorBody.model_validate(reply.json()).code == "attachments_too_large"
