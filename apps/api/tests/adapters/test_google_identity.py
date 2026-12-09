"""The Google adapter against a pretend Google: signed id_tokens and a key set, no network."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx2
import pytest
from joserfc import jwt
from joserfc.jwk import RSAKey

from adapters.fakes.clock import FixedClock
from adapters.providers.google import GoogleApp, GoogleEndpoints, GoogleIdentityProvider
from ports.identity_provider import LoginFailedError

NOW = datetime(2026, 12, 9, 8, tzinfo=UTC)
CLIENT_ID = "client-1"
ISSUER = "https://accounts.google.com"
ENDPOINTS = GoogleEndpoints(
    "https://idp.test/auth", "https://idp.test/token", "https://idp.test/keys", (ISSUER,)
)
KEY = RSAKey.generate_key(2048, {"kid": "k1"}, auto_kid=False)


def _claims(nonce: str, changes: dict[str, object] | None = None) -> dict[str, object]:
    base: dict[str, object] = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "sub": "123",
        "email": "a@example.com",
        "email_verified": True,
        "name": "An",
        "nonce": nonce,
        "iat": int(NOW.timestamp()),
        "exp": int(NOW.timestamp()) + 600,
    }
    return base | (changes or {})


def _provider(
    claims_for: dict[str, object] | None, key: RSAKey = KEY, token_status: int = 200
) -> tuple[GoogleIdentityProvider, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        if request.url.path == "/keys":
            return httpx2.Response(200, json={"keys": [KEY.as_dict(private=False)]})
        if token_status != 200:
            return httpx2.Response(token_status, json={"error": "invalid_grant"})
        token = jwt.encode({"alg": "RS256", "kid": "k1"}, claims_for or {}, key)
        return httpx2.Response(
            200, json={"access_token": "a", "token_type": "Bearer", "id_token": token}
        )

    app = GoogleApp(CLIENT_ID, "secret", "http://localhost/cb")
    provider = GoogleIdentityProvider(
        app, ENDPOINTS, FixedClock(NOW), timeout_s=5, transport=httpx2.MockTransport(handle)
    )
    return provider, seen


async def test_begin_asks_for_pkce_state_and_nonce() -> None:
    provider, _ = _provider(None)
    start = provider.begin()
    query = parse_qs(urlparse(start.url).query)
    assert query["state"] == [start.flow.state]
    assert query["nonce"] == [start.flow.nonce]
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == ["openid email profile"]
    assert "code_verifier" not in query and start.flow.code_verifier not in start.url


async def test_a_valid_id_token_gives_the_identity() -> None:
    provider, seen = _provider(None)
    flow = provider.begin().flow
    provider, seen = _provider(_claims(flow.nonce))
    identity = await provider.complete("the-code", flow)
    assert (identity.sub, identity.email, identity.name) == ("123", "a@example.com", "An")
    body = parse_qs(seen[0].content.decode())
    assert body["code"] == ["the-code"]
    assert body["code_verifier"] == [flow.code_verifier]


async def test_an_unverified_email_is_dropped() -> None:
    flow = _provider(None)[0].begin().flow
    provider, _ = _provider(_claims(flow.nonce, {"email_verified": False}))
    assert (await provider.complete("c", flow)).email is None


@pytest.mark.parametrize(
    "change",
    [
        {"aud": "someone-else"},
        {"iss": "https://evil.example"},
        {"exp": int(NOW.timestamp()) - 3600},
        {"nonce": "replayed"},
    ],
)
async def test_a_token_that_fails_a_check_is_refused(change: dict[str, object]) -> None:
    flow = _provider(None)[0].begin().flow
    provider, _ = _provider(_claims(flow.nonce, change))
    with pytest.raises(LoginFailedError):
        await provider.complete("c", flow)


async def test_a_token_signed_by_another_key_is_refused() -> None:
    flow = _provider(None)[0].begin().flow
    other = RSAKey.generate_key(2048, {"kid": "k1"})
    provider, _ = _provider(_claims(flow.nonce), key=other)
    with pytest.raises(LoginFailedError):
        await provider.complete("c", flow)


async def test_a_refused_code_is_a_failed_login() -> None:
    provider, _ = _provider(None, token_status=400)
    with pytest.raises(LoginFailedError):
        await provider.complete("bad", _provider(None)[0].begin().flow)
