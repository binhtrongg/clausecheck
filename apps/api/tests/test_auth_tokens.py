"""Cookies that are expired, altered, signed with another key or of the wrong kind are refused."""

from datetime import UTC, datetime, timedelta

import httpx

from adapters.fakes.clock import FixedClock
from app.auth.tokens import TokenKind, Tokens
from app.config import Settings
from app.main import create_app

NOW = datetime(2026, 12, 9, 8, tzinfo=UTC)
SECRET = "s" * 40
DAY = timedelta(days=1)


def _tokens(clock: FixedClock, secret: str = SECRET) -> Tokens:
    return Tokens(secret, clock)


def test_a_fresh_token_reads_back() -> None:
    tokens = _tokens(FixedClock(NOW))
    claims = tokens.read(tokens.issue("session", "u1", DAY, {"name": "An"}), "session")
    assert claims is not None
    assert (claims.subject, claims.extra) == ("u1", {"name": "An"})


def test_an_expired_token_is_refused() -> None:
    clock = FixedClock(NOW)
    tokens = _tokens(clock)
    token = tokens.issue("session", "u1", DAY)
    clock.advance(DAY + timedelta(seconds=1))
    assert tokens.read(token, "session") is None


def test_an_altered_token_is_refused() -> None:
    tokens = _tokens(FixedClock(NOW))
    header, payload, signature = tokens.issue("session", "u1", DAY).split(".")
    other = tokens.issue("session", "admin", DAY).split(".")[1]
    assert tokens.read(f"{header}.{other}.{signature}", "session") is None
    assert tokens.read(f"{header}.{payload}.{signature[:-2]}AA", "session") is None


def test_a_token_signed_with_another_key_is_refused() -> None:
    clock = FixedClock(NOW)
    forged = _tokens(clock, "f" * 40).issue("session", "u1", DAY)
    assert _tokens(clock).read(forged, "session") is None


def test_a_token_of_one_kind_is_not_accepted_as_another() -> None:
    tokens = _tokens(FixedClock(NOW))
    wrong_kinds: tuple[TokenKind, ...] = ("guest", "flow")
    for kind in wrong_kinds:
        token = tokens.issue(kind, "x", DAY)
        assert tokens.read(token, "session") is None


def _client() -> httpx.AsyncClient:
    app = create_app(Settings.model_validate({"jwt_secret": SECRET, "cookie_secure": False}))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_a_guest_cookie_cannot_be_used_as_a_session() -> None:
    async with _client() as client:
        guest = (await client.get("/api/me")).cookies["guest"]
        client.cookies.clear()
        client.cookies.set("session", guest)
        assert (await client.get("/api/me")).json()["kind"] == "guest"


async def test_the_login_cookie_is_scoped_to_the_login_path_and_is_no_session() -> None:
    async with _client() as client:
        started = await client.get("/api/auth/google/login")
        cookie = started.headers["set-cookie"]
        assert "Path=/api/auth/google" in cookie
        flow = started.cookies["oauth_flow"]
        client.cookies.clear()
        client.cookies.set("session", flow)
        assert (await client.get("/api/me")).json()["kind"] == "guest"
