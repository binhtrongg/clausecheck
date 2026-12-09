"""Upload and document status. A document turns ready on its second status poll."""

from datetime import timedelta

from fastapi import APIRouter, UploadFile

from contract.mock.state import ApiError, State, User, new_id, now
from contract.models import Document

ALLOWED_TYPES = ("application/pdf", "image/jpeg", "image/png")
MAX_BYTES = 10 * 1024 * 1024
MOCK_PAGES = 3
MOCK_TTL = timedelta(days=1)

router = APIRouter()


@router.post("/api/upload", status_code=202)
async def upload(file: UploadFile, user: User, state: State) -> Document:
    if file.content_type not in ALLOWED_TYPES:
        raise ApiError(415, "unsupported_file")
    if (file.size or 0) > MAX_BYTES:
        raise ApiError(413, "payload_too_large")
    if state.uploads_remaining == 0:
        raise ApiError(429, "quota_exceeded")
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


@router.get("/api/docs/{doc_id}")
async def document_status(doc_id: str, user: User, state: State) -> Document:
    document = state.documents.get(doc_id)
    if document is None:
        raise ApiError(404, "not_found")
    if document.status == "pending":
        done = document.pages_done > 0
        state.documents[doc_id] = document.model_copy(
            update={
                "status": "ready" if done else "pending",
                "pages_done": MOCK_PAGES if done else 1,
            }
        )
    return document
