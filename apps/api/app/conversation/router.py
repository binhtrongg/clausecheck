"""List, read and delete the caller's conversations."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.auth.subject import Subject
from app.conversation.service import ConversationService
from contract.models import (
    Conversation,
    ConversationList,
    ConversationSummary,
    RenameConversationRequest,
)

DEFAULT_PAGE = 20
MAX_PAGE = 100

SubjectDependency = Callable[[Request, Response], Awaitable[Subject]]


def conversation_router(
    service: ConversationService, current_subject: SubjectDependency
) -> APIRouter:
    router = APIRouter()
    CurrentSubject = Annotated[Subject, Depends(current_subject)]  # noqa: N806  # a type alias

    @router.get("/api/conversations")
    async def list_conversations(
        subject: CurrentSubject,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = DEFAULT_PAGE,
        cursor: str | None = None,
    ) -> ConversationList:
        return await service.list_for(subject, limit, cursor)

    @router.get("/api/conversations/{conversation_id}")
    async def get_conversation(conversation_id: str, subject: CurrentSubject) -> Conversation:
        return await service.get(subject, conversation_id)

    @router.patch("/api/conversations/{conversation_id}")
    async def rename_conversation(
        conversation_id: str, body: RenameConversationRequest, subject: CurrentSubject
    ) -> ConversationSummary:
        return await service.rename(subject, conversation_id, body.title)

    @router.delete("/api/conversations/{conversation_id}", status_code=204)
    async def delete_conversation(conversation_id: str, subject: CurrentSubject) -> None:
        await service.delete(subject, conversation_id)

    return router
