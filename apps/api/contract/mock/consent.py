"""Consent of the mock: kept in a cookie, so that each browser of a test has its own."""

from fastapi import APIRouter, Response

from contract.mock.state import CONSENT_COOKIE, ApiError, error_responses
from contract.models import ConsentRequest
from contract.notice import NOTICE_VERSION

router = APIRouter()


@router.post("/api/consent", status_code=204, responses=error_responses(403, 409, 422))
async def accept(body: ConsentRequest, response: Response) -> None:
    if body.notice_version != NOTICE_VERSION:
        raise ApiError(409, "consent_required")
    response.set_cookie(CONSENT_COOKIE, NOTICE_VERSION, httponly=True, samesite="lax")
