"""The auth endpoints of the contract, and the dependency that names the caller."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import RedirectResponse

from app.auth.service import AuthService, LoginRejectedError
from app.auth.subject import Subject
from app.http.client import request_address
from contract.models import Me

SESSION_COOKIE = "session"
GUEST_COOKIE = "guest"
FLOW_COOKIE = "oauth_flow"
LOGIN_PATH = "/api/auth/google"
FOUND = 302


@dataclass(frozen=True)
class CookieConfig:
    secure: bool
    session_ttl: timedelta
    guest_ttl: timedelta
    after_login: str


@dataclass(frozen=True)
class AuthModule:
    router: APIRouter
    current_subject: Callable[[Request, Response], Awaitable[Subject]]


def _set(
    response: Response, name: str, value: str, config: CookieConfig, ttl: timedelta, path: str = "/"
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=int(ttl.total_seconds()),
        path=path,
        httponly=True,
        secure=config.secure,
        samesite="lax",
    )


def build_auth_module(service: AuthService, config: CookieConfig) -> AuthModule:
    async def current_subject(request: Request, response: Response) -> Subject:
        resolved = service.resolve(
            request.cookies.get(SESSION_COOKIE), request.cookies.get(GUEST_COOKIE)
        )
        if resolved.new_guest_token is not None:
            _set(response, GUEST_COOKIE, resolved.new_guest_token, config, config.guest_ttl)
        return resolved.subject

    router = APIRouter()

    @router.get("/api/auth/google/login", status_code=FOUND, response_class=RedirectResponse)
    async def login() -> RedirectResponse:
        started = service.begin_login()
        response = RedirectResponse(started.url, status_code=FOUND)
        _set(response, FLOW_COOKIE, started.flow_token, config, timedelta(minutes=10), LOGIN_PATH)
        return response

    @router.get("/api/auth/google/callback", status_code=FOUND, response_class=RedirectResponse)
    async def callback(
        code: str, state: str, flow: Annotated[str | None, Cookie(alias=FLOW_COOKIE)] = None
    ) -> RedirectResponse:
        try:
            session = await service.finish_login(code, state, flow)
        except LoginRejectedError as exc:
            # A browser navigation: send it home with a reason instead of a JSON error.
            response = RedirectResponse(f"{config.after_login}?login_error={exc.reason}", FOUND)
        else:
            response = RedirectResponse(config.after_login, FOUND)
            _set(response, SESSION_COOKIE, session, config, config.session_ttl)
        response.delete_cookie(FLOW_COOKIE, path=LOGIN_PATH)
        return response

    @router.post("/api/auth/logout", status_code=204)
    async def logout(response: Response) -> None:
        response.delete_cookie(SESSION_COOKIE, path="/")

    @router.get("/api/me")
    async def me(request: Request, subject: Annotated[Subject, Depends(current_subject)]) -> Me:
        return await service.me(subject, request_address(request))

    return AuthModule(router, current_subject)
