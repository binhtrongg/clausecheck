"""HTTP only: read the request and stream the service's events as SSE."""

from collections.abc import AsyncIterator

from fastapi import APIRouter
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.chat.schemas import ChatBody
from app.chat.service import ChatService


async def _sse(service: ChatService, question: str) -> AsyncIterator[ServerSentEvent]:
    async for event in service.stream(question):
        yield ServerSentEvent(data=event.model_dump_json(), event=event.type, id=str(event.seq))


def chat_router(service: ChatService) -> APIRouter:
    router = APIRouter()

    @router.post("/api/chat")
    async def chat(body: ChatBody) -> EventSourceResponse:
        return EventSourceResponse(_sse(service, body.question))

    return router
