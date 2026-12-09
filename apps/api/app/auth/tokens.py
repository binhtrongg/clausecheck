"""Signed, expiring tokens (JWT, HS256) for sessions, guests and login attempts."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal

from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import OctKey
from joserfc.jwt import JWTClaimsRegistry

from ports.clock import Clock

ALGORITHM = "HS256"
MIN_SECRET_CHARS = 32
TokenKind = Literal["session", "guest", "flow"]


@dataclass(frozen=True)
class TokenClaims:
    subject: str
    extra: Mapping[str, str] = field(default_factory=dict)


class Tokens:
    def __init__(self, secret: str, clock: Clock) -> None:
        if len(secret) < MIN_SECRET_CHARS:
            raise ValueError(f"the token secret needs at least {MIN_SECRET_CHARS} characters")
        self._key = OctKey.import_key(secret)
        self._clock = clock

    def issue(
        self, kind: TokenKind, subject: str, ttl: timedelta, extra: Mapping[str, str] | None = None
    ) -> str:
        now = int(self._clock.now().timestamp())
        claims = {
            "sub": subject,
            "kind": kind,
            "iat": now,
            "exp": now + int(ttl.total_seconds()),
            **(extra or {}),
        }
        return jwt.encode({"alg": ALGORITHM}, claims, self._key)

    def read(self, token: str, kind: TokenKind) -> TokenClaims | None:
        """None for anything that is not a valid, unexpired token of this kind."""
        try:
            decoded = jwt.decode(token, self._key, algorithms=[ALGORITHM])
            registry = JWTClaimsRegistry(
                now=int(self._clock.now().timestamp()),
                exp={"essential": True},
                sub={"essential": True},
                kind={"essential": True, "value": kind},
            )
            registry.validate(decoded.claims)
        except (JoseError, ValueError):
            return None
        claims = decoded.claims
        subject = claims["sub"]
        if not isinstance(subject, str):
            return None
        reserved = {"sub", "kind", "iat", "exp"}
        extra = {k: v for k, v in claims.items() if k not in reserved and isinstance(v, str)}
        return TokenClaims(subject, extra)
