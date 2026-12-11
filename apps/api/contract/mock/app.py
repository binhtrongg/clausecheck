"""Run with: uv run uvicorn contract.mock.app:app --port 8000"""

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from contract.mock import auth, chat, consent, conversations, documents, health, laws
from contract.mock.state import ApiError, MockState, new_id, refuse_foreign_origin
from contract.models import RETRY_AFTER_HEADER, ApiErrorCode, ErrorBody


def _error(status: int, code: ApiErrorCode, retry_after: int | None = None) -> JSONResponse:
    body = ErrorBody(code=code, request_id=new_id("req"))
    headers = {RETRY_AFTER_HEADER: str(retry_after)} if retry_after is not None else None
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


async def _on_api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # registered for ApiError only
    return _error(exc.status, exc.code, exc.retry_after)


async def _on_invalid_request(request: Request, exc: Exception) -> JSONResponse:
    return _error(422, "invalid_request")


def create_mock_app() -> FastAPI:
    app = FastAPI(
        title="Labour law assistant API",
        version="0.1.0",
        dependencies=[Depends(refuse_foreign_origin)],
    )
    app.state.mock = MockState()
    app.add_exception_handler(ApiError, _on_api_error)
    app.add_exception_handler(RequestValidationError, _on_invalid_request)
    for module in (auth, chat, consent, conversations, documents, health, laws):
        app.include_router(module.router)
    return app


app = create_mock_app()
