"""Sign-in, guests, logout and the Origin check, with the fake identity provider."""

import httpx
from fastapi import FastAPI

from app.config import Settings
from app.main import create_app
from contract.models import Me

ORIGIN = "http://localhost:5173"
SECRET = "x" * 40


def _app() -> FastAPI:
    # No https in tests, so the Secure flag would stop httpx from replaying cookies.
    return create_app(Settings.model_validate({"jwt_secret": SECRET, "cookie_secure": False}))


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _sign_in(client: httpx.AsyncClient) -> httpx.Response:
    started = await client.get("/api/auth/google/login")
    return await client.get(started.headers["location"])


async def test_a_new_caller_is_a_guest_and_keeps_the_same_cookie() -> None:
    async with _client(_app()) as client:
        first = await client.get("/api/me")
        second = await client.get("/api/me")
    assert first.json()["kind"] == "guest"
    guest_limit = Settings().guest_cookie_daily_limit
    assert first.json()["quota"] == {"questions_remaining": guest_limit, "uploads_remaining": 0}
    assert "guest=" in first.headers["set-cookie"]
    assert "set-cookie" not in second.headers


async def test_cookies_are_httponly_and_samesite_lax() -> None:
    async with _client(_app()) as client:
        cookie = (await client.get("/api/me")).headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


async def test_login_makes_a_user_and_logout_ends_the_session() -> None:
    async with _client(_app()) as client:
        done = await _sign_in(client)
        assert done.status_code == 302
        me = (await client.get("/api/me")).json()
        assert (me["kind"], me["email"]) == ("user", "user@example.com")
        assert me["quota"]["uploads_remaining"] == 5
        out = await client.post("/api/auth/logout")
        assert out.status_code == 204
        assert (await client.get("/api/me")).json()["kind"] == "guest"


async def test_a_callback_with_another_state_is_refused() -> None:
    async with _client(_app()) as client:
        await client.get("/api/auth/google/login")
        done = await client.get("/api/auth/google/callback?code=fake-code&state=forged")
        assert done.headers["location"].endswith("login_error=state")
        assert (await client.get("/api/me")).json()["kind"] == "guest"


async def test_a_callback_without_a_login_is_refused() -> None:
    async with _client(_app()) as client:
        done = await client.get("/api/auth/google/callback?code=fake-code&state=any")
    assert done.headers["location"].endswith("login_error=state")


async def test_a_forged_session_cookie_is_not_trusted() -> None:
    async with _client(_app()) as client:
        client.cookies.set("session", "not.a.token")
        assert (await client.get("/api/me")).json()["kind"] == "guest"


async def test_a_write_from_another_origin_is_forbidden() -> None:
    async with _client(_app()) as client:
        refused = await client.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
        allowed = await client.post("/api/auth/logout", headers={"Origin": ORIGIN})
        absent = await client.post("/api/auth/logout")
    assert refused.status_code == 403
    assert refused.json()["code"] == "forbidden"
    assert (allowed.status_code, absent.status_code) == (204, 204)


async def test_reads_ignore_origin_and_every_reply_has_a_request_id() -> None:
    async with _client(_app()) as client:
        reply = await client.get("/api/me", headers={"Origin": "https://evil.example"})
        missing = await client.get("/api/nothing")
    assert reply.status_code == 200
    assert reply.headers["x-request-id"]
    assert missing.json() == {"code": "not_found", "request_id": missing.headers["x-request-id"]}


async def test_me_and_the_auth_routes_match_the_contract() -> None:
    app = _app()
    async with _client(app) as client:
        Me.model_validate((await client.get("/api/me")).json())
    served = set(app.openapi()["paths"])
    promised = {"/api/me", "/api/auth/logout", "/api/auth/google/login"}
    assert promised | {"/api/auth/google/callback"} <= served
