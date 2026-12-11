"""A real app whose pipeline is replaced by a quick fake, and a client for it."""

import asyncio
from collections.abc import Sequence

import httpx
import pytest
from fastapi import FastAPI

from agent.answer import Answer
from agent.context import RunContext
from app.composition.container import Container
from app.config import Settings
from app.main import create_app
from events.emitter import RunEmitter
from events.schema import CitationBlock, TextBlock, TextDelta, Usage
from ports.llm_client import ChatMessage
from tests.consent_support import accept_notice

SECRET = "s" * 40


def chat_app(
    monkeypatch: pytest.MonkeyPatch,
    gate: asyncio.Event | None = None,
    reached: asyncio.Event | None = None,
    **settings: object,
) -> FastAPI:
    base: dict[str, object] = {"jwt_secret": SECRET, "cookie_secure": False}
    app = create_app(Settings.model_validate(base | settings))
    container: Container = app.state.container

    async def answer(
        question: str,
        emitter: RunEmitter,
        history: Sequence[ChatMessage] = (),
        context: RunContext | None = None,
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


def client_for(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def ask_over_http(
    client: httpx.AsyncClient, question: str, conversation_id: str | None = None
) -> str:
    await accept_notice(client)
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
