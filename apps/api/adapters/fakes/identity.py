"""An identity provider that signs everyone in as one fixed person, without any network."""

import secrets

from ports.identity_provider import Identity, LoginFailedError, LoginFlow, LoginStart

FAKE_CODE = "fake-code"
CALLBACK_PATH = "/api/auth/google/callback"


class FakeIdentityProvider:
    def __init__(self, identity: Identity | None = None) -> None:
        self._identity = identity or Identity("fake-sub", "user@example.com", "Mock User")

    def begin(self) -> LoginStart:
        flow = LoginFlow(secrets.token_urlsafe(16), secrets.token_urlsafe(16), "fake-verifier")
        return LoginStart(f"{CALLBACK_PATH}?code={FAKE_CODE}&state={flow.state}", flow)

    async def complete(self, code: str, flow: LoginFlow) -> Identity:
        if code != FAKE_CODE:
            raise LoginFailedError("the fake provider only accepts its own code")
        return self._identity
