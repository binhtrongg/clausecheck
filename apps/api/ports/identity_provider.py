"""IdentityProvider port: sign in with an external account (OpenID Connect, code flow)."""

from dataclasses import dataclass
from typing import Protocol

from ports.errors import PortError


class LoginFailedError(PortError):
    """The provider refused the code, or its answer could not be trusted."""


@dataclass(frozen=True)
class Identity:
    sub: str
    email: str | None = None
    name: str | None = None


@dataclass(frozen=True)
class LoginFlow:
    """Secrets of one login attempt, kept by the caller between the two steps."""

    state: str
    nonce: str
    code_verifier: str


@dataclass(frozen=True)
class LoginStart:
    url: str
    flow: LoginFlow


class IdentityProvider(Protocol):
    def begin(self) -> LoginStart:
        """The address to send the browser to, and the secrets to check on its return."""
        ...

    async def complete(self, code: str, flow: LoginFlow) -> Identity:
        """Exchange the code; raise LoginFailedError unless the identity is verified."""
        ...
