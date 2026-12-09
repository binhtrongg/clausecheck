"""A scripted SSE run. Special questions reproduce the failures the web app must handle."""

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from sse_starlette import EventSourceResponse, ServerSentEvent

from adapters.system_clock import SystemClock
from contract.mock.state import (
    RETENTION,
    USER,
    ApiError,
    MockState,
    State,
    Subject,
    new_id,
    now,
    owned_conversation,
)
from contract.models import ChatRequest, Conversation, Message
from events.emitter import RunEmitter
from events.schema import (
    CitationBlock,
    ErrorCode,
    Event,
    StatusDelta,
    StepBlock,
    TextBlock,
    TextDelta,
    Usage,
)

DELAY_S = 0.05
ANSWER = ("Đây là câu trả lời giả để dựng giao diện. ", "Thời gian thử việc xem [Điều 25].")
# question -> (code, retryable)
FAILURES: dict[str, tuple[ErrorCode, bool]] = {
    "mock:quota": ("quota_exceeded", False),
    "mock:budget": ("budget_exceeded", False),
    "mock:blocked": ("input_blocked", False),
    "mock:upstream": ("upstream_error", True),
}

router = APIRouter()


class _ListSink:
    def __init__(self) -> None:
        self.events: list[Event] = []

    async def emit(self, event: Event) -> None:
        self.events.append(event)


def _check(body: ChatRequest, subject: str, state: MockState) -> None:
    if body.question == "mock:busy":
        raise ApiError(409, "conversation_busy")
    if body.document_ids and subject != USER:
        raise ApiError(403, "forbidden")
    for doc_id in body.document_ids:
        if doc_id not in state.documents:
            raise ApiError(404, "not_found")
        if state.documents[doc_id].status != "ready":
            raise ApiError(409, "document_not_ready")


def _conversation(body: ChatRequest, subject: str, state: MockState) -> Conversation:
    if body.conversation_id is not None:
        return owned_conversation(state, subject, body.conversation_id)
    conversation = Conversation(
        id=new_id("c"),
        preview=body.question[:80],
        created_at=now(),
        updated_at=now(),
        expires_at=now() + RETENTION[subject],
        running=False,
        messages=[],
    )
    state.conversations[conversation.id] = (subject, conversation)
    return conversation


def _store(conversation: Conversation, run_id: str, question: str, answer: str) -> None:
    for role, content in (("user", question), ("assistant", answer)):
        conversation.messages.append(
            Message.model_validate(
                {
                    "id": new_id("m"),
                    "run_id": run_id,
                    "role": role,
                    "content": content,
                    "status": "complete",
                    "created_at": now(),
                }
            )
        )
    conversation.updated_at = now()


async def _answer(emitter: RunEmitter) -> None:
    async with emitter.block(StepBlock(kind="search_law", label="Đang tìm điều luật")) as step:
        await emitter.delta(step, StatusDelta(text="tìm được 1 điều"))
    async with emitter.block(TextBlock()) as text:
        for part in ANSWER:
            await emitter.delta(text, TextDelta(text=part))
    async with emitter.block(CitationBlock(law_id="lao-dong-2019", article_no=25)):
        pass
    await emitter.run_stop(Usage(input_tokens=100, output_tokens=40))


async def _charge(emitter: RunEmitter, state: MockState) -> None:
    state.questions_remaining = max(state.questions_remaining - 1, 0)
    await emitter.quota_update(state.questions_remaining)


async def _block_by_guard(emitter: RunEmitter, state: MockState) -> None:
    """A blocked question is still charged, and the guard reports its decision as a step."""
    await _charge(emitter, state)
    async with emitter.block(StepBlock(kind="guard", label="Đang kiểm tra câu hỏi")) as step:
        await emitter.delta(step, StatusDelta(text="câu hỏi bị chặn"))


async def _events(
    body: ChatRequest, run_id: str, conversation: Conversation, state: MockState
) -> list[Event]:
    sink = _ListSink()
    emitter = RunEmitter(sink, SystemClock(), run_id=run_id)
    await emitter.run_start(conversation.id)
    failure = FAILURES.get(body.question)
    if failure is not None:
        if failure[0] == "input_blocked":
            await _block_by_guard(emitter, state)
        await emitter.error(failure[0], retryable=failure[1])
        return sink.events
    await _charge(emitter, state)
    await _answer(emitter)
    _store(conversation, run_id, body.question, "".join(ANSWER))
    return sink.events


async def _stream(events: list[Event]) -> AsyncIterator[ServerSentEvent]:
    for event in events:
        await asyncio.sleep(DELAY_S)
        yield ServerSentEvent(data=event.model_dump_json(), event=event.type, id=str(event.seq))


@router.post(
    "/api/chat",
    response_class=EventSourceResponse,
    responses={200: {"description": "SSE stream; each `data` is one `Event`"}},
)
async def chat(body: ChatRequest, subject: Subject, state: State) -> EventSourceResponse:
    _check(body, subject, state)
    conversation = _conversation(body, subject, state)
    run_id = new_id("r")
    state.runs[run_id] = subject
    return EventSourceResponse(_stream(await _events(body, run_id, conversation, state)))
