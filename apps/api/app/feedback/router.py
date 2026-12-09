"""POST /api/feedback."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.auth.subject import Subject
from app.feedback.service import FeedbackService
from contract.models import FeedbackRequest

SubjectDependency = Callable[[Request, Response], Awaitable[Subject]]


def feedback_router(service: FeedbackService, current_subject: SubjectDependency) -> APIRouter:
    router = APIRouter()

    @router.post("/api/feedback", status_code=204)
    async def feedback(
        body: FeedbackRequest, subject: Annotated[Subject, Depends(current_subject)]
    ) -> None:
        await service.submit(subject, body.run_id, body.value, body.note)

    return router
