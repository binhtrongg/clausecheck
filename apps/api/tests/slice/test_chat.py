"""POST /api/chat streams the run as SSE, and reports failures as an error event."""

import dataclasses

import httpx
from fastapi import FastAPI
from pydantic import TypeAdapter

from app.chat.router import chat_router
from app.composition import build_container
from app.config import Settings
from app.main import create_app
from events.schema import Event
from tests.consent_support import accept_notice
from tests.slice.support import build_pipeline, chat_for, fixed_subject


async def _post(app: FastAPI, *, accept: bool = False) -> list[Event]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        if accept:
            await accept_notice(client)
        response = await client.post("/api/chat", json={"question": "hỏi"})
    assert response.headers["content-type"].startswith("text/event-stream")
    adapter: TypeAdapter[Event] = TypeAdapter(Event)
    return [
        adapter.validate_json(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


async def test_chat_streams_the_whole_run() -> None:
    container = dataclasses.replace(
        build_container(Settings()), pipeline=await build_pipeline(["Đúng [Điều 2]."])
    )
    app = FastAPI()
    app.include_router(chat_router(chat_for(container), fixed_subject))
    types = [event.type for event in await _post(app)]
    assert types[0] == "run_start"
    assert types[-1] == "run_stop"


async def test_chat_reports_upstream_failure() -> None:
    # The default configuration has no index, so retrieval fails.
    events = await _post(create_app(Settings(cookie_secure=False)), accept=True)
    assert events[-1].type == "error"
    assert [e.type for e in events].count("block_start") == [e.type for e in events].count(
        "block_stop"
    )
