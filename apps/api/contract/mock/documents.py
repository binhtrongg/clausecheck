"""Upload and document status. A document leaves `pending` on its second status poll.

It ends `failed` when the file name contains "fail", else `ready`. A file name containing
"toolarge" is refused with 413, a type other than PDF, JPEG or PNG with 415, and once the
uploads are spent the 429 carries the real time left until the quota resets (00:00 UTC).
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, UploadFile

from contract.mock.state import (
    ApiError,
    State,
    User,
    error_responses,
    new_id,
    now,
    require_consent,
    seconds_until_quota_reset,
)
from contract.models import Document

ALLOWED_TYPES = ("application/pdf", "image/jpeg", "image/png")
MAX_BYTES = 10 * 1024 * 1024
TOO_LARGE_MARK = "toolarge"  # a file name with this is refused as too big, without sending 10 MB
MOCK_PAGES = 3
MOCK_TTL = timedelta(days=1)

router = APIRouter()


@router.post(
    "/api/upload",
    status_code=202,
    dependencies=[Depends(require_consent)],
    responses=error_responses(401, 403, 413, 415, 422, 429),
)
async def upload(file: UploadFile, user: User, state: State) -> Document:
    if file.content_type not in ALLOWED_TYPES:
        raise ApiError(415, "unsupported_file")
    if (file.size or 0) > MAX_BYTES or TOO_LARGE_MARK in (file.filename or ""):
        raise ApiError(413, "payload_too_large")
    if state.uploads_remaining == 0:
        raise ApiError(429, "quota_exceeded", seconds_until_quota_reset())
    state.uploads_remaining -= 1
    document = Document(
        doc_id=new_id("d"),
        filename=file.filename or "file",
        status="pending",
        pages=MOCK_PAGES,
        pages_done=0,
        error_code=None,
        expires_at=now() + MOCK_TTL,
    )
    state.documents[document.doc_id] = document
    return document


@router.get("/api/docs/{doc_id}", responses=error_responses(401, 404))
async def document_status(doc_id: str, user: User, state: State) -> Document:
    document = state.documents.get(doc_id)
    if document is None:
        raise ApiError(404, "not_found")
    if document.status == "pending":
        state.documents[doc_id] = _next_status(document)
    return document


def _next_status(document: Document) -> Document:
    if document.pages_done == 0:
        return document.model_copy(update={"pages_done": 1})
    if "fail" in document.filename:
        return document.model_copy(update={"status": "failed", "error_code": "ocr_failed"})
    return document.model_copy(update={"status": "ready", "pages_done": MOCK_PAGES})
