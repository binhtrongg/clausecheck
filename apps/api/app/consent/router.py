"""HTTP only: POST /api/consent, and the dependency that refuses callers who have not accepted."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.auth.subject import Subject
from app.consent.service import ConsentService
from contract.models import ConsentRequest

SubjectDependency = Callable[[Request, Response], Awaitable[Subject]]


def consented(service: ConsentService, current_subject: SubjectDependency) -> SubjectDependency:
    """The caller of an endpoint that sends data to a provider."""

    async def subject_with_consent(request: Request, response: Response) -> Subject:
        subject = await current_subject(request, response)
        await service.require(subject)
        return subject

    return subject_with_consent


def consent_router(service: ConsentService, current_subject: SubjectDependency) -> APIRouter:
    router = APIRouter()

    @router.post("/api/consent", status_code=204)
    async def accept(
        body: ConsentRequest, subject: Annotated[Subject, Depends(current_subject)]
    ) -> None:
        await service.accept(subject, body.notice_version)

    return router
