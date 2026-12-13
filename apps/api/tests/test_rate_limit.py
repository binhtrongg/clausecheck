"""Rate limits: auth routes per address; chat per address and per cookie; windows reset."""

import httpx

from app.config import Settings
from app.http.rate_limit import WINDOW_SECONDS, FixedWindowCounter
from app.main import create_app
from tests.consent_support import accept_notice


def _client(**limits: int) -> httpx.AsyncClient:
    settings = Settings.model_validate(
        {"jwt_secret": "s" * 40, "cookie_secure": False, "rate_limit_auth_per_ip": 3} | limits
    )
    transport = httpx.ASGITransport(app=create_app(settings), client=("198.51.100.1", 1234))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


def test_a_window_counts_then_resets() -> None:
    clock = [0.0]
    counter = FixedWindowCounter(lambda: clock[0])
    assert [counter.wait_seconds("k", 2) for _ in range(3)] == [0, 0, 60]
    clock[0] = 12.2
    assert counter.wait_seconds("k", 2) == 48  # whole seconds until the window ends, rounded up
    assert counter.wait_seconds("other", 2) == 0
    clock[0] = WINDOW_SECONDS + 12.2
    assert counter.wait_seconds("k", 2) == 0


async def test_auth_routes_are_limited_per_address_with_a_contract_error() -> None:
    async with _client() as client:
        codes = [(await client.get("/api/auth/google/login")).status_code for _ in range(4)]
        refused = await client.get("/api/auth/google/login")
        health = await client.get("/health")
    assert codes == [302, 302, 302, 429]
    assert refused.json() == {"code": "rate_limited", "request_id": refused.headers["x-request-id"]}
    assert 1 <= int(refused.headers["retry-after"]) <= WINDOW_SECONDS
    assert "retry-after" not in health.headers


async def test_uploads_are_limited_per_address_before_anything_else_is_checked() -> None:
    async with _client(rate_limit_upload_per_ip=2) as client:
        codes = []
        for _ in range(3):
            reply = await client.post("/api/upload", files={"file": ("a.pdf", b"%PDF-")})
            codes.append(reply.status_code)
    # The first two get as far as the notice check (403); the third never reaches it.
    assert codes == [403, 403, 429]


async def test_routes_outside_the_rules_are_not_limited() -> None:
    async with _client() as client:
        codes = {(await client.get("/api/me")).status_code for _ in range(10)}
    assert codes == {200}


async def test_chat_is_limited_per_cookie() -> None:
    async with _client(rate_limit_chat_per_cookie=2, rate_limit_chat_per_ip=100) as client:
        await accept_notice(client)  # one guest cookie, kept for every request below
        codes = [
            (await client.post("/api/chat", json={"question": "hỏi"})).status_code for _ in range(3)
        ]
    assert codes == [200, 200, 429]


async def test_chat_is_limited_per_address_for_a_caller_who_changes_cookies() -> None:
    async with _client(rate_limit_chat_per_cookie=100, rate_limit_chat_per_ip=2) as client:
        codes = []
        for index in range(3):
            client.cookies.clear()
            client.cookies.set("guest", f"cookie-{index}")
            codes.append((await client.post("/api/chat", json={"question": "hỏi"})).status_code)
    # A caller with a new cookie has not accepted the notice, and is still counted.
    assert codes == [403, 403, 429]
