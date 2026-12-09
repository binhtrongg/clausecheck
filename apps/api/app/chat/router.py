"""HTTP only: read the request and stream the service's events as SSE."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.auth.subject import Subject
from app.chat.schemas import ChatBody
from app.chat.service import ChatService
from app.chat.state import Caller, OpenedChat
from app.http.client import request_address

SubjectDependency = Callable[[Request, Response], Awaitable[Subject]]


async def _sse(service: ChatService, opened: OpenedChat) -> AsyncIterator[ServerSentEvent]:
    async for event in service.stream(opened):
        yield ServerSentEvent(data=event.model_dump_json(), event=event.type, id=str(event.seq))


def chat_router(service: ChatService, current_subject: SubjectDependency) -> APIRouter:
    router = APIRouter()

    @router.post("/api/chat")
    async def chat(
        body: ChatBody,
        request: Request,
        pending: Response,
        subject: Annotated[Subject, Depends(current_subject)],
    ) -> EventSourceResponse:
        caller = Caller(subject, request_address(request))
        # Raises before any byte is sent, so a bad or busy conversation is a plain HTTP error.
        opened = await service.open(body.question, caller, body.conversation_id, body.document_ids)
        stream = EventSourceResponse(_sse(service, opened))
        # A returned response does not pick up headers set on `pending`, such as a new guest cookie.
        stream.headers.raw.extend(pending.headers.raw)
        return stream

    return router
