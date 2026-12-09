"""Sign-in without Google: the login route goes straight to the callback."""

from fastapi import APIRouter, Response
from fastapi.responses import RedirectResponse

from contract.mock.state import SESSION_COOKIE, USER, State, Subject, error_responses
from contract.models import Me, Quota

router = APIRouter()


@router.get("/api/auth/google/login", status_code=302, response_class=RedirectResponse)
async def login() -> RedirectResponse:
    return RedirectResponse("/api/auth/google/callback?code=mock&state=mock", status_code=302)


@router.get("/api/auth/google/callback", status_code=302, response_class=RedirectResponse)
async def callback(code: str, state: str) -> RedirectResponse:
    response = RedirectResponse("/", status_code=302)
    response.set_cookie(SESSION_COOKIE, USER, httponly=True, samesite="lax")
    return response


@router.post("/api/auth/logout", status_code=204, responses=error_responses(403))
async def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE)


@router.get("/api/me")
async def me(subject: Subject, state: State) -> Me:
    signed_in = subject == USER
    return Me(
        kind="user" if signed_in else "guest",
        email="user@example.com" if signed_in else None,
        name="Mock User" if signed_in else None,
        quota=Quota(
            questions_remaining=state.questions_remaining,
            uploads_remaining=state.uploads_remaining if signed_in else 0,
        ),
    )
