"""The mock server follows the contract, and the exported files match the code."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import TypeAdapter

from contract.export import OUTPUT_DIR, openapi_document, render, type_schema
from contract.mock.app import create_mock_app
from events.schema import Event

PDF = {"file": ("hop-dong.pdf", b"%PDF-", "application/pdf")}


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_mock_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def _chat(client: httpx.AsyncClient, question: str) -> list[Event]:
    response = await client.post("/api/chat", json={"question": question})
    adapter: TypeAdapter[Event] = TypeAdapter(Event)
    return [
        adapter.validate_json(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def test_exported_files_are_up_to_date() -> None:
    document = openapi_document()
    for name, value in (("openapi.json", document), ("schema.json", type_schema(document))):
        committed = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))
        assert committed == json.loads(render(value)), "run: uv run python -m contract.export"


async def test_a_run_is_numbered_closed_and_stored(client: httpx.AsyncClient) -> None:
    events = await _chat(client, "Thử việc tối đa bao lâu?")
    types = [event.type for event in events]
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert types.count("block_start") == types.count("block_stop")
    assert (types[0], types[-1]) == ("run_start", "run_stop")
    listed = (await client.get("/api/conversations")).json()["items"]
    detail = (await client.get(f"/api/conversations/{listed[0]['id']}")).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]


async def test_budget_failure_ends_the_stream_without_retry(client: httpx.AsyncClient) -> None:
    last = (await _chat(client, "mock:budget"))[-1]
    assert last.type == "error"
    assert (last.code, last.retryable) == ("budget_exceeded", False)


async def test_another_subject_gets_not_found(client: httpx.AsyncClient) -> None:
    await _chat(client, "hỏi")
    conversation_id = (await client.get("/api/conversations")).json()["items"][0]["id"]
    await client.get("/api/auth/google/callback?code=x&state=y")
    response = await client.get(f"/api/conversations/{conversation_id}")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


async def test_upload_needs_sign_in_and_becomes_ready(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/upload", files=PDF)).status_code == 401
    await client.get("/api/auth/google/callback?code=x&state=y")
    doc_id = (await client.post("/api/upload", files=PDF)).json()["doc_id"]
    statuses = [(await client.get(f"/api/docs/{doc_id}")).json()["status"] for _ in range(3)]
    assert statuses[-1] == "ready"


async def test_article_comes_from_the_parsed_law(client: httpx.AsyncClient) -> None:
    article = (await client.get("/api/laws/lao-dong-2019/articles/25")).json()
    assert article["title"] == "Thời gian thử việc"
    assert len(article["clauses"]) == 4
    assert (await client.get("/api/laws/khac/articles/25")).status_code == 404
