"""HTTP only: POST /api/upload and GET /api/docs/{doc_id}."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, UploadFile

from app.auth.subject import Subject
from app.http.client import request_address
from app.http.errors import ApiError
from app.upload.service import HTTP_TOO_LARGE, UploadService
from contract.models import Document

SubjectDependency = Callable[[Request, Response], Awaitable[Subject]]


def upload_router(
    service: UploadService,
    subjects: tuple[SubjectDependency, SubjectDependency],
    max_bytes: int,
) -> APIRouter:
    """`subjects`: whoever is calling, and the same once they accepted the data notice."""
    current_subject, consented_subject = subjects
    router = APIRouter()
    CurrentSubject = Annotated[Subject, Depends(current_subject)]  # noqa: N806  # a type alias

    ConsentedSubject = Annotated[Subject, Depends(consented_subject)]  # noqa: N806  # a type alias

    @router.post("/api/upload", status_code=202)
    async def upload(file: UploadFile, request: Request, subject: ConsentedSubject) -> Document:
        # Read one byte past the limit: enough to know it is too big, without keeping it all.
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ApiError(HTTP_TOO_LARGE, "payload_too_large")
        return await service.accept(subject, request_address(request), file.filename or "", data)

    @router.get("/api/docs/{doc_id}")
    async def document_status(doc_id: str, subject: CurrentSubject) -> Document:
        return await service.status(subject, doc_id)

    return router
