"""The mock server follows the contract, and the exported files match the code."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import BaseModel, Field, TypeAdapter

from contract.export import OUTPUT_DIR, openapi_document, render, type_schema
from contract.mock.app import create_mock_app
from contract.models import Me, Ready
from events.schema import ErrorEvent, Event
from tests.consent_support import accept_notice

PDF = {"file": ("hop-dong.pdf", b"%PDF-", "application/pdf")}


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_mock_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        await accept_notice(http)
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


async def _questions_remaining(client: httpx.AsyncClient) -> int:
    return Me.model_validate((await client.get("/api/me")).json()).quota.questions_remaining


async def test_spent_quota_is_a_final_event_and_charges_nothing(
    client: httpx.AsyncClient,
) -> None:
    before = await _questions_remaining(client)
    events = await _chat(client, "mock:quota")
    assert (await client.get("/api/conversations")).json()["items"] == []
    assert [event.type for event in events] == ["run_start", "error"]
    last = events[-1]
    assert isinstance(last, ErrorEvent)
    assert (last.code, last.retryable) == ("quota_exceeded", False)
    assert await _questions_remaining(client) == before


async def test_blocked_question_reports_the_guard_step_and_is_charged(
    client: httpx.AsyncClient,
) -> None:
    before = await _questions_remaining(client)
    events = await _chat(client, "mock:blocked")
    assert [event.type for event in events] == [
        "run_start",
        "quota_update",
        "block_start",
        "block_delta",
        "block_stop",
        "error",
    ]
    last = events[-1]
    assert isinstance(last, ErrorEvent)
    assert (last.code, last.retryable) == ("input_blocked", False)
    assert await _questions_remaining(client) == before - 1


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


async def test_conversations_are_paged_and_keep_citation_references(
    client: httpx.AsyncClient,
) -> None:
    for question in ("một", "hai", "ba"):
        await _chat(client, question)
    first = (await client.get("/api/conversations?limit=2")).json()
    rest = (await client.get(f"/api/conversations?limit=2&cursor={first['next_cursor']}")).json()
    assert (len(first["items"]), len(rest["items"]), rest["next_cursor"]) == (2, 1, None)
    detail = (await client.get(f"/api/conversations/{rest['items'][0]['id']}")).json()
    assert detail["messages"][-1]["citations"] == [
        {"law_id": "lao-dong-2019", "article_no": 25, "clause_no": None}
    ]


async def test_header_switches_subject_and_a_bad_file_fails(client: httpx.AsyncClient) -> None:
    client.headers["X-Mock-User"] = "user"
    files = {"file": ("fail.pdf", b"%PDF-", "application/pdf")}
    doc_id = (await client.post("/api/upload", files=files)).json()["doc_id"]
    statuses = [(await client.get(f"/api/docs/{doc_id}")).json()["status"] for _ in range(3)]
    assert statuses == ["pending", "pending", "failed"]


async def test_busy_conversation_is_refused_before_the_stream(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/chat", json={"question": "mock:busy"})
    assert (response.status_code, response.json()["code"]) == (409, "conversation_busy")


class _HeaderDoc(BaseModel):
    header_schema: dict[str, str | int] = Field(alias="schema")


class _ResponseDoc(BaseModel):
    headers: dict[str, _HeaderDoc] = {}


class _OperationDoc(BaseModel):
    responses: dict[str, _ResponseDoc] = {}


class _OpenApiDoc(BaseModel):
    paths: dict[str, dict[str, _OperationDoc]]


def test_every_429_in_the_contract_declares_retry_after() -> None:
    document = _OpenApiDoc.model_validate(openapi_document())
    declared = [
        (path, method, operation.responses["429"])
        for path, methods in document.paths.items()
        for method, operation in methods.items()
        if "429" in operation.responses
    ]
    assert declared, "no 429 found: the check would pass for nothing"
    for path, method, response in declared:
        header = response.headers["Retry-After"]
        assert header.header_schema == {"type": "integer", "minimum": 1}, (path, method)


async def test_the_mock_sends_retry_after_with_a_429(client: httpx.AsyncClient) -> None:
    limited = await client.post("/api/chat", json={"question": "mock:ratelimit"})
    assert (limited.status_code, limited.json()["code"]) == (429, "rate_limited")
    assert limited.headers["retry-after"] == "30"
    await client.get("/api/me", headers={"X-Mock-User": "user"})
    exhausted = None
    for _ in range(10):
        exhausted = await client.post("/api/upload", files=PDF, headers={"X-Mock-User": "user"})
        if exhausted.status_code == 429:
            break
    assert exhausted is not None and exhausted.status_code == 429
    assert exhausted.json()["code"] == "quota_exceeded"
    assert int(exhausted.headers["retry-after"]) >= 1


def test_the_contract_has_liveness_and_readiness_with_a_503_body() -> None:
    paths = _OpenApiDoc.model_validate(openapi_document()).paths
    assert "/health" in paths and "/health/ready" in paths
    assert "503" in paths["/health/ready"]["get"].responses


async def test_the_mock_answers_readiness_in_the_contract_shape(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).json() == {"status": "ok"}
    reply = await client.get("/health/ready")
    assert Ready.model_validate(reply.json()).status == "ok"
