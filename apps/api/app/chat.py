"""POST /api/chat: run the answer pipeline and stream its events over SSE."""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.composition import Container
from events.emitter import RunEmitter
from ports.errors import BudgetExceededError, PortError
from ports.event_sink import StreamingEventSink

logger = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 4000


class ChatBody(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)


async def _run(container: Container, question: str, sink: StreamingEventSink) -> None:
    emitter = RunEmitter(sink, container.clock, run_id=f"r_{uuid.uuid4().hex}")
    try:
        with container.meter.run_scope():
            await container.pipeline.run(question, emitter)
    except BudgetExceededError as exc:
        logger.error("run %s: budget exceeded: %s", emitter.run_id, exc)
        await emitter.error("budget_exceeded", retryable=False)
    except PortError as exc:
        logger.error("run %s: upstream failure: %s", emitter.run_id, exc)
        await emitter.error("upstream_error", retryable=True)
    except Exception as exc:
        # Only the type is logged: messages of unexpected errors may quote user content.
        logger.error("run %s failed: %s", emitter.run_id, type(exc).__name__)
        await emitter.error("internal_error", retryable=False)
    finally:
        await sink.close()


async def stream_run(container: Container, question: str) -> AsyncIterator[ServerSentEvent]:
    """Yield each event as it happens; stop the run if the client goes away."""
    sink = container.new_event_sink()
    task = asyncio.create_task(_run(container, question, sink))
    try:
        async for event in sink.stream():
            yield ServerSentEvent(data=event.model_dump_json(), event=event.type, id=str(event.seq))
        await task
    finally:
        task.cancel()


def chat_router(container: Container) -> APIRouter:
    router = APIRouter()

    @router.post("/api/chat")
    async def chat(body: ChatBody) -> EventSourceResponse:
        return EventSourceResponse(stream_run(container, body.question))

    return router
