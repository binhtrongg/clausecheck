"""HTTP only: read the request and stream the service's events as SSE."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.auth.subject import Subject
from app.chat.schemas import ChatBody
from app.chat.service import Caller, ChatService
from app.http.client import request_address

SubjectDependency = Callable[[Request, Response], Awaitable[Subject]]


async def _sse(
    service: ChatService, question: str, caller: Caller
) -> AsyncIterator[ServerSentEvent]:
    async for event in service.stream(question, caller):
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
        stream = EventSourceResponse(
            _sse(service, body.question, Caller(subject, request_address(request)))
        )
        # A returned response does not pick up headers set on `pending`, such as a new guest cookie.
        stream.headers.raw.extend(pending.headers.raw)
        return stream

    return router
