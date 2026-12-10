"""Errors in the shape of the contract: {code, request_id}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.consent.errors import ConsentRequiredError, NoticeOutdatedError
from app.conversation.errors import ConversationBusyError, ConversationNotFoundError
from app.feedback.errors import RunNotFoundError
from app.http.request_context import current_request_id
from app.law.service import ArticleNotFoundError
from app.upload.errors import AttachmentsTooLargeError, DocumentNotFoundError, DocumentNotReadyError
from contract.models import RETRY_AFTER_HEADER, ApiErrorCode, ErrorBody
from ports.conversation_repository import InvalidCursorError

FORBIDDEN = 403
NOT_FOUND = 404
CONFLICT = 409
UNPROCESSABLE = 422
SERVER_ERROR = 500


class ApiError(Exception):
    def __init__(self, status: int, code: ApiErrorCode, retry_after: int | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def error_response(status: int, code: ApiErrorCode, retry_after: int | None = None) -> JSONResponse:
    body = ErrorBody(code=code, request_id=current_request_id())
    headers = {RETRY_AFTER_HEADER: str(retry_after)} if retry_after is not None else None
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


async def _api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # registered for ApiError only
    return error_response(exc.status, exc.code, exc.retry_after)


async def _invalid(request: Request, exc: Exception) -> JSONResponse:
    return error_response(UNPROCESSABLE, "invalid_request")


async def _attachments_too_large(request: Request, exc: Exception) -> JSONResponse:
    return error_response(UNPROCESSABLE, "attachments_too_large")


async def _not_found(request: Request, exc: Exception) -> JSONResponse:
    return error_response(NOT_FOUND, "not_found")


async def _busy(request: Request, exc: Exception) -> JSONResponse:
    return error_response(CONFLICT, "conversation_busy")


async def _document_not_ready(request: Request, exc: Exception) -> JSONResponse:
    return error_response(CONFLICT, "document_not_ready")


async def _consent_required(request: Request, exc: Exception) -> JSONResponse:
    return error_response(FORBIDDEN, "consent_required")


async def _notice_outdated(request: Request, exc: Exception) -> JSONResponse:
    return error_response(CONFLICT, "consent_required")


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # registered for it only
    if exc.status_code == NOT_FOUND:
        return error_response(NOT_FOUND, "not_found")
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    return error_response(SERVER_ERROR, "internal_error")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(ConsentRequiredError, _consent_required)
    app.add_exception_handler(NoticeOutdatedError, _notice_outdated)
    app.add_exception_handler(RequestValidationError, _invalid)
    app.add_exception_handler(InvalidCursorError, _invalid)
    app.add_exception_handler(ConversationNotFoundError, _not_found)
    app.add_exception_handler(RunNotFoundError, _not_found)
    app.add_exception_handler(ConversationBusyError, _busy)
    app.add_exception_handler(DocumentNotFoundError, _not_found)
    app.add_exception_handler(DocumentNotReadyError, _document_not_ready)
    app.add_exception_handler(AttachmentsTooLargeError, _attachments_too_large)
    app.add_exception_handler(ArticleNotFoundError, _not_found)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected)
