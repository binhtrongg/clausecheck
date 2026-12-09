"""Login, sessions and guests. No HTTP and no cookies here."""

import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from app.auth.subject import Subject
from app.auth.tokens import Tokens
from contract.models import Me, Quota
from ports.clock import Clock
from ports.identity_provider import IdentityProvider, LoginFailedError, LoginFlow
from ports.quota_repository import QuotaRepository
from ports.user_repository import UserRepository

logger = logging.getLogger(__name__)

GUEST_ID_PREFIX = "g_"
GUEST_ID_BYTES = 16
FLOW_TTL = timedelta(minutes=10)


@dataclass(frozen=True)
class QuotaLimits:
    guest_questions: int
    user_questions: int
    user_uploads: int


@dataclass(frozen=True)
class AuthTimes:
    session_ttl: timedelta
    guest_ttl: timedelta


@dataclass(frozen=True)
class LoginRedirect:
    url: str
    flow_token: str


@dataclass(frozen=True)
class Resolved:
    subject: Subject
    new_guest_token: str | None = None


class LoginRejectedError(Exception):
    def __init__(self, reason: Literal["state", "provider"]) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class AuthDependencies:
    identity: IdentityProvider
    users: UserRepository
    quota: QuotaRepository
    tokens: Tokens
    clock: Clock


class AuthService:
    def __init__(
        self, dependencies: AuthDependencies, limits: QuotaLimits, times: AuthTimes
    ) -> None:
        self._deps = dependencies
        self._limits = limits
        self._times = times

    def begin_login(self) -> LoginRedirect:
        started = self._deps.identity.begin()
        flow = started.flow
        token = self._deps.tokens.issue(
            "flow",
            flow.state,
            FLOW_TTL,
            {"nonce": flow.nonce, "verifier": flow.code_verifier},
        )
        return LoginRedirect(started.url, token)

    async def finish_login(self, code: str, state: str, flow_token: str | None) -> str:
        """Return the session token, or raise LoginRejectedError."""
        claims = self._deps.tokens.read(flow_token, "flow") if flow_token else None
        nonce, verifier = (
            (claims.extra.get("nonce"), claims.extra.get("verifier")) if claims else (None, None)
        )
        if claims is None or nonce is None or verifier is None:
            raise LoginRejectedError("state")
        if not hmac.compare_digest(state.encode(), claims.subject.encode()):
            raise LoginRejectedError("state")
        try:
            identity = await self._deps.identity.complete(code, LoginFlow(state, nonce, verifier))
        except LoginFailedError as exc:
            raise LoginRejectedError("provider") from exc
        user = await self._deps.users.get_or_create(identity.sub, self._deps.clock.now())
        # Name and address live only in the cookie: the users table keeps no personal data.
        extra = {k: v for k, v in (("name", identity.name), ("email", identity.email)) if v}
        return self._deps.tokens.issue("session", user.id, self._times.session_ttl, extra)

    def resolve(self, session_token: str | None, guest_token: str | None) -> Resolved:
        tokens = self._deps.tokens
        session = tokens.read(session_token, "session") if session_token else None
        if session is not None:
            subject = Subject(
                session.subject, "user", session.extra.get("name"), session.extra.get("email")
            )
            return Resolved(subject)
        guest = tokens.read(guest_token, "guest") if guest_token else None
        if guest is not None:
            return Resolved(Subject(guest.subject, "guest"))
        guest_id = f"{GUEST_ID_PREFIX}{secrets.token_urlsafe(GUEST_ID_BYTES)}"
        token = tokens.issue("guest", guest_id, self._times.guest_ttl)
        return Resolved(Subject(guest_id, "guest"), token)

    async def me(self, subject: Subject) -> Me:
        used = await self._deps.quota.usage(subject.id, self._deps.clock.now().date())
        signed_in = subject.kind == "user"
        question_limit = self._limits.user_questions if signed_in else self._limits.guest_questions
        upload_limit = self._limits.user_uploads if signed_in else 0
        return Me(
            kind=subject.kind,
            email=subject.email,
            name=subject.name,
            quota=Quota(
                questions_remaining=max(question_limit - used.questions, 0),
                uploads_remaining=max(upload_limit - used.uploads, 0),
            ),
        )
