"""POST /api/chat of the mock: the HTTP checks, storage, and the SSE response."""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from sse_starlette import EventSourceResponse, ServerSentEvent

from adapters.system_clock import SystemClock
from contract.mock import scenarios
from contract.mock.state import (
    MOCK_RETRY_AFTER_S,
    RETENTION,
    USER,
    ApiError,
    MockState,
    State,
    Subject,
    error_responses,
    new_id,
    now,
    owned_conversation,
    require_consent,
)
from contract.models import ChatRequest, Conversation, Message
from events.emitter import RunEmitter
from events.schema import Event

# An attached file whose name has this counts as over the attachment token ceiling.
HUGE_MARK = "huge"
DELAY_S = 0.05
LONG_DELAY_S = 0.4
PING_S = 15
LONG_PING_S = 1

router = APIRouter()


class ListSink:
    def __init__(self) -> None:
        self.events: list[Event] = []

    async def emit(self, event: Event) -> None:
        self.events.append(event)


def _check(body: ChatRequest, subject: str, state: MockState) -> None:
    if body.question == "mock:busy":
        raise ApiError(409, "conversation_busy")
    if body.question == "mock:ratelimit":
        raise ApiError(429, "rate_limited", MOCK_RETRY_AFTER_S)
    if body.document_ids and subject != USER:
        raise ApiError(401, "unauthorized")
    for doc_id in body.document_ids:
        if doc_id not in state.documents:
            raise ApiError(404, "not_found")
        if state.documents[doc_id].status != "ready":
            raise ApiError(409, "document_not_ready")
    if any(HUGE_MARK in state.documents[doc_id].filename for doc_id in body.document_ids):
        raise ApiError(422, "attachments_too_large")


def _new_conversation(question: str, subject: str) -> Conversation:
    return Conversation(
        id=new_id("c"),
        title=question[:40],
        preview=question[:80],
        created_at=now(),
        updated_at=now(),
        expires_at=now() + RETENTION[subject],
        running=False,
        messages=[],
    )


def _store(
    conversation: Conversation, run_id: str, question: str, outcome: scenarios.Outcome
) -> None:
    asked = Message(
        id=new_id("m"),
        run_id=run_id,
        role="user",
        content=question,
        status="complete",
        citations=[],
        feedback=None,
        created_at=now(),
    )
    replied = Message(
        id=new_id("m"),
        run_id=run_id,
        role="assistant",
        content=outcome.content,
        status=outcome.status,
        citations=list(outcome.citations),
        feedback=None,
        created_at=now(),
    )
    conversation.messages.extend([asked, replied])
    conversation.updated_at = now()


async def _events(body: ChatRequest, subject: str, state: MockState) -> list[Event]:
    scenario = scenarios.SCENARIOS.get(body.question, scenarios.answer)
    conversation = (
        owned_conversation(state, subject, body.conversation_id) if body.conversation_id else None
    )
    stored = scenario not in scenarios.REJECTED
    if conversation is None and stored:
        conversation = _new_conversation(body.question, subject)
        state.conversations[conversation.id] = (subject, conversation)
    run_id = new_id("r")
    state.runs[run_id] = subject
    sink = ListSink()
    emitter = RunEmitter(sink, SystemClock(), run_id=run_id)
    await emitter.run_start(conversation.id if conversation else None)
    run = scenarios.Run(emitter, state.questions_remaining)
    outcome = await scenario(run)
    state.questions_remaining = run.remaining
    if conversation is not None and stored:
        _store(conversation, run_id, body.question, outcome)
    return sink.events


def to_sse(event: Event) -> ServerSentEvent:
    return ServerSentEvent(data=event.model_dump_json(), event=event.type, id=str(event.seq))


async def _stream(events: list[Event], delay_s: float) -> AsyncIterator[ServerSentEvent]:
    for event in events:
        await asyncio.sleep(delay_s)
        yield to_sse(event)


@router.post(
    "/api/chat",
    dependencies=[Depends(require_consent)],
    response_class=EventSourceResponse,
    responses={
        200: {"description": "SSE stream; each `data` is one `Event`"},
        **error_responses(401, 403, 404, 409, 422, 429),
    },
)
async def chat(body: ChatRequest, subject: Subject, state: State) -> EventSourceResponse:
    _check(body, subject, state)
    slow = body.question == "mock:long"
    events = await _events(body, subject, state)
    return EventSourceResponse(
        _stream(events, LONG_DELAY_S if slow else DELAY_S),
        ping=LONG_PING_S if slow else PING_S,
    )
