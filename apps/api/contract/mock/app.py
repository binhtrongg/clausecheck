"""Run with: uv run uvicorn contract.mock.app:app --port 8000"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from contract.mock import auth, chat, conversations, documents, laws
from contract.mock.state import ApiError, MockState, new_id
from contract.models import ApiErrorCode, ErrorBody

ERROR_STATUSES = (401, 403, 404, 409, 413, 415, 422, 429)


def _error(status: int, code: ApiErrorCode) -> JSONResponse:
    body = ErrorBody(code=code, request_id=new_id("req"))
    return JSONResponse(body.model_dump(), status_code=status)


async def _on_api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # registered for ApiError only
    return _error(exc.status, exc.code)


async def _on_invalid_request(request: Request, exc: Exception) -> JSONResponse:
    return _error(422, "invalid_request")


def create_mock_app() -> FastAPI:
    app = FastAPI(
        title="Labour law assistant API",
        version="0.1.0",
        responses={status: {"model": ErrorBody} for status in ERROR_STATUSES},
    )
    app.state.mock = MockState()
    app.add_exception_handler(ApiError, _on_api_error)
    app.add_exception_handler(RequestValidationError, _on_invalid_request)
    for module in (auth, chat, conversations, documents, laws):
        app.include_router(module.router)
    return app


app = create_mock_app()
