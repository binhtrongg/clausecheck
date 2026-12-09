"""List, read and delete conversations, and rate a run."""

from fastapi import APIRouter

from contract.mock.state import ApiError, State, Subject, owned_conversation
from contract.models import Conversation, ConversationList, ConversationSummary, FeedbackRequest

router = APIRouter()


@router.get("/api/conversations")
async def list_conversations(subject: Subject, state: State) -> ConversationList:
    mine = [c for owner, c in state.conversations.values() if owner == subject]
    mine.sort(key=lambda conversation: conversation.updated_at, reverse=True)
    fields = set(ConversationSummary.model_fields)
    return ConversationList(
        items=[ConversationSummary.model_validate(c.model_dump(include=fields)) for c in mine]
    )


@router.get("/api/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, subject: Subject, state: State) -> Conversation:
    return owned_conversation(state, subject, conversation_id)


@router.delete("/api/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str, subject: Subject, state: State) -> None:
    if owned_conversation(state, subject, conversation_id).running:
        raise ApiError(409, "conversation_busy")
    del state.conversations[conversation_id]


@router.post("/api/feedback", status_code=204)
async def feedback(body: FeedbackRequest, subject: Subject, state: State) -> None:
    if state.runs.get(body.run_id) != subject:
        raise ApiError(404, "not_found")
