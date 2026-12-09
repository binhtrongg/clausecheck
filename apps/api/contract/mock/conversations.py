"""List, read and delete conversations, and rate a run."""

from typing import Annotated

from fastapi import APIRouter, Query

from contract.mock.state import ApiError, State, Subject, error_responses, owned_conversation
from contract.models import (
    Conversation,
    ConversationList,
    ConversationSummary,
    FeedbackRequest,
    RenameConversationRequest,
)

DEFAULT_PAGE = 20
MAX_PAGE = 100

router = APIRouter()


@router.get("/api/conversations", responses=error_responses(422))
async def list_conversations(
    subject: Subject,
    state: State,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = DEFAULT_PAGE,
    cursor: str | None = None,
) -> ConversationList:
    mine = [c for owner, c in state.conversations.values() if owner == subject]
    mine.sort(key=lambda conversation: conversation.updated_at, reverse=True)
    ids = [conversation.id for conversation in mine]
    if cursor is not None and cursor not in ids:
        raise ApiError(422, "invalid_request")
    start = 0 if cursor is None else ids.index(cursor) + 1
    page = mine[start : start + limit]
    fields = set(ConversationSummary.model_fields)
    return ConversationList(
        items=[ConversationSummary.model_validate(c.model_dump(include=fields)) for c in page],
        next_cursor=page[-1].id if start + limit < len(mine) else None,
    )


@router.get("/api/conversations/{conversation_id}", responses=error_responses(404))
async def get_conversation(conversation_id: str, subject: Subject, state: State) -> Conversation:
    return owned_conversation(state, subject, conversation_id)


@router.patch("/api/conversations/{conversation_id}", responses=error_responses(403, 404, 422))
async def rename_conversation(
    conversation_id: str, body: RenameConversationRequest, subject: Subject, state: State
) -> ConversationSummary:
    conversation = owned_conversation(state, subject, conversation_id)
    conversation.title = body.title
    return ConversationSummary.model_validate(
        conversation.model_dump(include=set(ConversationSummary.model_fields))
    )


@router.delete(
    "/api/conversations/{conversation_id}",
    status_code=204,
    responses=error_responses(403, 404, 409),
)
async def delete_conversation(conversation_id: str, subject: Subject, state: State) -> None:
    if owned_conversation(state, subject, conversation_id).running:
        raise ApiError(409, "conversation_busy")
    del state.conversations[conversation_id]


@router.post("/api/feedback", status_code=204, responses=error_responses(403, 404, 422))
async def feedback(body: FeedbackRequest, subject: Subject, state: State) -> None:
    if state.runs.get(body.run_id) != subject:
        raise ApiError(404, "not_found")
    for _, conversation in state.conversations.values():
        conversation.messages = [
            message.model_copy(update={"feedback": body.value})
            if message.run_id == body.run_id and message.role == "assistant"
            else message
            for message in conversation.messages
        ]
