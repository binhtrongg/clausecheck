"""The real server against the contract: routes, status codes, bodies and the event stream.

Fake adapters throughout, so nothing here costs money. The contract is the committed
openapi.json; bodies are checked with the contract's own models.
"""

import asyncio
import dataclasses
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from pydantic import BaseModel, TypeAdapter

from adapters.fakes.readiness import FakeProbe
from app.composition import build_container
from app.composition.container import Container
from app.config import Settings
from app.main import create_app
from contract.export import OUTPUT_DIR
from contract.models import (
    Alive,
    Article,
    Conversation,
    ConversationList,
    Document,
    ErrorBody,
    Me,
    Ready,
)
from events.schema import Event, RunStart
from tests.consent_support import accept_notice
from tests.http_support import chat_app, client_for
from tests.upload_support import LONG_TEXT, text_pdf

ORIGIN = {"Origin": "http://localhost:5173"}
FOREIGN = {"Origin": "https://evil.example"}
CONTRACT: dict[str, dict[str, dict[str, object]]] = json.loads(
    (OUTPUT_DIR / "openapi.json").read_text(encoding="utf-8")
)["paths"]
EVENTS: TypeAdapter[Event] = TypeAdapter(Event)
PDF = ("hop-dong.pdf", text_pdf(LONG_TEXT), "application/pdf")


def declared(method: str, path: str) -> set[int]:
    """Status codes the contract lists for a route, matched by its template."""
    for template, operations in CONTRACT.items():
        if template.split("/") == _template_for(path, template):
            return {int(code) for code in operations[method.lower()]["responses"]}  # type: ignore[attr-defined]  # openapi.json is untyped
    raise AssertionError(f"{method} {path} is not in the contract")


def _template_for(path: str, template: str) -> list[str]:
    parts, shape = path.split("/"), template.split("/")
    if len(parts) != len(shape):
        return []
    return [t if t.startswith("{") else p for p, t in zip(parts, shape, strict=True)]


def parse[ModelT: BaseModel](model: type[ModelT], reply: httpx.Response) -> ModelT:
    return model.model_validate(reply.json())


def check(reply: httpx.Response, method: str, path: str, status: int) -> httpx.Response:
    assert reply.status_code == status, reply.text
    assert status in declared(method, path), f"{status} is not declared for {method} {path}"
    # The 503 of /health/ready has the readiness body, not an error body.
    is_json = reply.headers.get("content-type", "").startswith("application/json")
    if status >= 400 and is_json and path != "/health/ready":
        parse(ErrorBody, reply)
    return reply


def events_of(reply: httpx.Response) -> list[Event]:
    return [
        EVENTS.validate_json(line.removeprefix("data: "))
        for line in reply.text.splitlines()
        if line.startswith("data: ")
    ]


@pytest.fixture
async def client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(chat_app(monkeypatch)) as http:
        await accept_notice(http)
        yield http


async def sign_in(client: httpx.AsyncClient) -> None:
    started = await client.get("/api/auth/google/login")
    await client.get(started.headers["location"])
    await accept_notice(client)


async def wait_until_ready(client: httpx.AsyncClient, doc_id: str) -> Document:
    for _ in range(100):
        reply = await client.get(f"/api/docs/{doc_id}")
        document = parse(Document, reply)
        if document.status != "pending":
            return document
        await asyncio.sleep(0.02)
    raise AssertionError("the document stayed pending")


def test_every_route_of_the_contract_exists_in_the_real_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = chat_app(monkeypatch).openapi()["paths"]
    missing = [
        (method, path)
        for path, operations in CONTRACT.items()
        for method in operations
        if method not in real.get(path, {})
    ]
    assert missing == []


async def test_health_me_and_the_article_answer_in_the_contract_shape(
    client: httpx.AsyncClient,
) -> None:
    parse(Alive, check(await client.get("/health"), "GET", "/health", 200))
    ready = parse(Ready, check(await client.get("/health/ready"), "GET", "/health/ready", 200))
    assert ready.status == "ok"
    me = parse(Me, check(await client.get("/api/me"), "GET", "/api/me", 200))
    assert me.quota.questions_remaining > 0
    path = "/api/laws/lao-dong-2019/articles/25"
    article = parse(Article, check(await client.get(path), "GET", path, 200))
    assert (article.law_id, article.article_no) == ("lao-dong-2019", 25)
    assert article.text and article.clauses
    for bad in ("/api/laws/lao-dong-2019/articles/9999", "/api/laws/other/articles/25"):
        check(await client.get(bad), "GET", bad, 404)
    check(await client.get("/api/laws/lao-dong-2019/articles/x"), "GET", path, 422)


async def test_a_chat_run_follows_the_event_order_and_is_stored(
    client: httpx.AsyncClient,
) -> None:
    reply = check(
        await client.post("/api/chat", json={"question": "Thử việc?"}), "POST", "/api/chat", 200
    )
    assert reply.headers["content-type"].startswith("text/event-stream")
    events = events_of(reply)
    types = [event.type for event in events]
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert types[0] == "run_start" and types[-1] == "run_stop"
    assert types.count("block_start") == types.count("block_stop")
    assert "quota_update" in types
    listed = parse(
        ConversationList,
        check(await client.get("/api/conversations"), "GET", "/api/conversations", 200),
    )
    path = f"/api/conversations/{listed.items[0].id}"
    detail = parse(Conversation, check(await client.get(path), "GET", path, 200))
    assert [m.role for m in detail.messages] == ["user", "assistant"]
    check(await client.delete(path, headers=ORIGIN), "DELETE", path, 204)
    check(await client.get(path), "GET", path, 404)


async def test_chat_errors_that_come_before_the_stream_use_contract_codes(
    client: httpx.AsyncClient,
) -> None:
    empty = await client.post("/api/chat", json={"question": ""})
    check(empty, "POST", "/api/chat", 422)
    assert parse(ErrorBody, empty).code == "invalid_request"
    body = {"question": "hỏi", "document_ids": ["d_x"]}
    check(await client.post("/api/chat", json=body), "POST", "/api/chat", 401)  # a guest
    await sign_in(client)
    check(await client.post("/api/chat", json=body), "POST", "/api/chat", 404)
    foreign = await client.post("/api/chat", json={"question": "hỏi"}, headers=FOREIGN)
    check(foreign, "POST", "/api/chat", 403)
    assert parse(ErrorBody, foreign).code == "forbidden"
    gone = await client.get("/api/conversations/c_none")
    assert (
        parse(ErrorBody, check(gone, "GET", "/api/conversations/c_none", 404)).code == "not_found"
    )


async def test_feedback_follows_the_contract(client: httpx.AsyncClient) -> None:
    run_id = events_of(await client.post("/api/chat", json={"question": "hỏi"}))[0].run_id
    ok = await client.post("/api/feedback", json={"run_id": run_id, "value": "up"})
    check(ok, "POST", "/api/feedback", 204)
    missing = await client.post("/api/feedback", json={"run_id": "r_none", "value": "up"})
    check(missing, "POST", "/api/feedback", 404)
    check(await client.post("/api/feedback", json={"run_id": run_id}), "POST", "/api/feedback", 422)
    check(
        await client.post("/api/feedback", json={"run_id": run_id, "value": "up"}, headers=FOREIGN),
        "POST",
        "/api/feedback",
        403,
    )


async def test_upload_and_docs_follow_the_contract(client: httpx.AsyncClient) -> None:
    check(await client.post("/api/upload", files={"file": PDF}), "POST", "/api/upload", 401)
    check(await client.get("/api/docs/d_x"), "GET", "/api/docs/d_x", 401)
    await sign_in(client)
    bad = await client.post("/api/upload", files={"file": ("a.txt", b"x", "text/plain")})
    check(bad, "POST", "/api/upload", 415)
    assert parse(ErrorBody, bad).code == "unsupported_file"
    check(await client.post("/api/upload"), "POST", "/api/upload", 422)
    accepted = check(
        await client.post("/api/upload", files={"file": PDF}), "POST", "/api/upload", 202
    )
    document = parse(Document, accepted)
    assert document.status == "pending"
    path = f"/api/docs/{document.doc_id}"
    parse(Document, check(await client.get(path), "GET", path, 200))
    assert (await wait_until_ready(client, document.doc_id)).status == "ready"
    check(await client.get("/api/docs/d_none"), "GET", "/api/docs/{doc_id}", 404)
    chat = await client.post(
        "/api/chat", json={"question": "hỏi", "document_ids": [document.doc_id]}
    )
    assert events_of(check(chat, "POST", "/api/chat", 200))[-1].type == "run_stop"


async def test_upload_limits_use_413_and_429_with_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch, upload_max_bytes=2000, user_daily_uploads=1)
    async with client_for(app) as client:
        await sign_in(client)
        big = await client.post("/api/upload", files={"file": ("a.pdf", b"%PDF-" + b"0" * 3000)})
        assert parse(ErrorBody, check(big, "POST", "/api/upload", 413)).code == "payload_too_large"
        check(await client.post("/api/upload", files={"file": PDF}), "POST", "/api/upload", 202)
        spent = await client.post("/api/upload", files={"file": PDF})
        check(spent, "POST", "/api/upload", 429)
        assert parse(ErrorBody, spent).code == "quota_exceeded"
        assert int(spent.headers["retry-after"]) > 0


async def test_a_document_that_is_not_ready_is_409_and_one_over_the_ceiling_is_422(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch, attachment_direct_max_tokens=3)
    async with client_for(app) as client:
        await sign_in(client)
        document = parse(
            Document,
            await client.post(
                "/api/upload", files={"file": ("a.pdf", text_pdf(LONG_TEXT), "application/pdf")}
            ),
        )
        early = await client.post(
            "/api/chat", json={"question": "hỏi", "document_ids": [document.doc_id]}
        )
        if early.status_code == 409:  # the background read had not finished yet
            assert (
                parse(ErrorBody, check(early, "POST", "/api/chat", 409)).code
                == "document_not_ready"
            )
        await wait_until_ready(client, document.doc_id)
        over = await client.post(
            "/api/chat", json={"question": "hỏi", "document_ids": [document.doc_id]}
        )
        check(over, "POST", "/api/chat", 422)
        assert parse(ErrorBody, over).code == "attachments_too_large"


def test_the_real_app_builds_with_default_settings() -> None:
    assert create_app(Settings()).title


async def test_readiness_is_503_with_the_contract_body_when_a_dependency_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def with_failing_qdrant(*args: Any, **kwargs: Any) -> Container:  # noqa: ANN401  # forwards
        container = build_container(*args, **kwargs)
        probes = (FakeProbe("postgres"), FakeProbe("qdrant", fails=True))
        return dataclasses.replace(container, readiness=probes)

    monkeypatch.setattr("app.main.build_container", with_failing_qdrant)
    async with client_for(chat_app(monkeypatch)) as client:
        reply = check(await client.get("/health/ready"), "GET", "/health/ready", 503)
        ready = parse(Ready, reply)
        assert (ready.status, ready.checks) == (
            "unavailable",
            {"postgres": "ok", "qdrant": "failed"},
        )
        assert "down" not in reply.text  # the cause stays in the server's log
        check(await client.get("/health"), "GET", "/health", 200)  # alive although not ready


async def test_a_busy_conversation_is_409_before_the_stream_opens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, reached = asyncio.Event(), asyncio.Event()
    async with client_for(chat_app(monkeypatch, gate, reached)) as client:
        await accept_notice(client)
        gate.set()
        first = events_of(await client.post("/api/chat", json={"question": "câu một"}))[0]
        assert isinstance(first, RunStart) and first.conversation_id
        gate.clear()
        body = {"question": "câu hai", "conversation_id": first.conversation_id}
        running = asyncio.create_task(client.post("/api/chat", json=body))
        async with asyncio.timeout(2):
            await reached.wait()
        busy = await client.post("/api/chat", json=body)
        assert parse(ErrorBody, check(busy, "POST", "/api/chat", 409)).code == "conversation_busy"
        assert "text/event-stream" not in busy.headers["content-type"]
        path = f"/api/conversations/{first.conversation_id}"
        check(await client.delete(path, headers=ORIGIN), "DELETE", path, 409)
        gate.set()
        await running
