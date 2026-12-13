"""The caller's address behind Caddy and Cloudflare: believed only from our own network."""

from ipaddress import ip_network

import httpx
import pytest
from fastapi import FastAPI
from starlette.types import Message, Receive, Scope, Send

from app.config import Settings
from app.http.client_address import ClientAddressMiddleware, Network, TrustedProxy
from app.main import create_app
from tests.consent_support import accept_notice
from tests.http_support import chat_app

EDGE = ip_network("172.30.0.0/24")
CADDY = ("172.30.0.2", 4000)
OUTSIDER = ("203.0.113.9", 4000)
REAL = "198.51.100.7"
OTHER = "198.51.100.8"


async def _seen(
    peer: tuple[str, int],
    headers: dict[str, str],
    *,
    trusted_proxy: TrustedProxy,
    networks: tuple[Network, ...] = (EDGE,),
) -> str:
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["client"][0])

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        return None

    scope: Scope = {
        "type": "http",
        "client": peer,
        "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
    }
    await ClientAddressMiddleware(app, networks, trusted_proxy)(scope, receive, send)
    return seen[0]


async def test_cloudflare_header_is_believed_from_the_trusted_network() -> None:
    caller = await _seen(CADDY, {"CF-Connecting-IP": REAL}, trusted_proxy="cloudflare")
    assert caller == REAL


async def test_cloudflare_header_from_an_untrusted_peer_is_ignored() -> None:
    caller = await _seen(OUTSIDER, {"CF-Connecting-IP": REAL}, trusted_proxy="cloudflare")
    assert caller == OUTSIDER[0]


async def test_cloudflare_header_is_ignored_when_the_flag_is_off() -> None:
    caller = await _seen(CADDY, {"CF-Connecting-IP": REAL}, trusted_proxy="none")
    assert caller == CADDY[0]


async def test_a_cloudflare_header_that_is_not_an_address_is_ignored() -> None:
    caller = await _seen(CADDY, {"CF-Connecting-IP": "not-an-ip"}, trusted_proxy="cloudflare")
    assert caller == CADDY[0]


async def test_forwarded_for_from_a_trusted_peer_is_used_with_or_without_the_flag() -> None:
    off = await _seen(CADDY, {"X-Forwarded-For": REAL}, trusted_proxy="none")
    on = await _seen(CADDY, {"X-Forwarded-For": REAL}, trusted_proxy="cloudflare")
    assert (off, on) == (REAL, REAL)


async def test_forwarded_for_skips_our_own_proxies_from_the_right() -> None:
    chain = f"{OTHER}, {REAL}, 172.30.0.5"
    assert await _seen(CADDY, {"X-Forwarded-For": chain}, trusted_proxy="none") == REAL


async def test_forwarded_for_from_an_untrusted_peer_is_ignored() -> None:
    caller = await _seen(OUTSIDER, {"X-Forwarded-For": REAL}, trusted_proxy="none")
    assert caller == OUTSIDER[0]


async def test_no_trusted_network_means_no_header_is_ever_believed() -> None:
    headers = {"CF-Connecting-IP": REAL, "X-Forwarded-For": OTHER}
    caller = await _seen(CADDY, headers, trusted_proxy="cloudflare", networks=())
    assert caller == CADDY[0]


def _guest_client(app: FastAPI, peer: tuple[str, int], address: str | None) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, client=peer)
    headers = {"CF-Connecting-IP": address} if address else {}
    return httpx.AsyncClient(transport=transport, base_url="http://test", headers=headers)


async def _asks(client: httpx.AsyncClient) -> str:
    await accept_notice(client)
    reply = await client.post("/api/chat", json={"question": "hỏi"})
    return "quota_exceeded" if '"code":"quota_exceeded"' in reply.text else "answered"


async def test_the_guest_limit_by_address_tells_two_header_values_apart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(
        monkeypatch,
        trusted_networks=[EDGE],
        trusted_proxy="cloudflare",
        guest_ip_daily_limit=1,
    )
    async with _guest_client(app, CADDY, REAL) as first:
        assert await _asks(first) == "answered"
    async with _guest_client(app, CADDY, OTHER) as second:
        assert await _asks(second) == "answered"
    # A new cookie from the first address finds that address already used up.
    async with _guest_client(app, CADDY, REAL) as again:
        assert await _asks(again) == "quota_exceeded"


async def test_a_forged_header_from_outside_does_not_buy_more_questions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(
        monkeypatch,
        trusted_networks=[EDGE],
        trusted_proxy="cloudflare",
        guest_ip_daily_limit=1,
    )
    results = []
    for forged in (REAL, OTHER, "192.0.2.1"):
        async with _guest_client(app, OUTSIDER, forged) as client:
            results.append(await _asks(client))
    assert results == ["answered", "quota_exceeded", "quota_exceeded"]


async def test_with_the_flag_off_the_header_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = chat_app(monkeypatch, trusted_networks=[EDGE], guest_ip_daily_limit=1)
    results = []
    for address in (REAL, OTHER):
        async with _guest_client(app, CADDY, address) as client:
            results.append(await _asks(client))
    assert results == ["answered", "quota_exceeded"]


async def test_rate_limits_count_the_real_address_including_uploads() -> None:
    settings = Settings.model_validate(
        {
            "jwt_secret": "s" * 40,
            "cookie_secure": False,
            "trusted_networks": [EDGE],
            "trusted_proxy": "cloudflare",
            "rate_limit_upload_per_ip": 1,
        }
    )
    app = create_app(settings)
    codes = []
    for address in (REAL, REAL, OTHER):
        async with _guest_client(app, CADDY, address) as client:
            reply = await client.post("/api/upload", files={"file": ("a.pdf", b"%PDF-")})
            codes.append(reply.status_code)
    # 403: past the rate limit, stopped at the data notice. 429: the same address again.
    assert codes == [403, 429, 403]


def test_the_settings_read_the_flag_and_the_networks_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLAUSECHECK_TRUSTED_PROXY", "cloudflare")
    monkeypatch.setenv("CLAUSECHECK_TRUSTED_NETWORKS", '["172.30.0.0/24"]')
    settings = Settings()
    assert settings.trusted_proxy == "cloudflare"
    assert settings.trusted_networks == (EDGE,)


def test_the_flag_is_off_by_default_and_trusts_no_network() -> None:
    settings = Settings()
    assert (settings.trusted_proxy, settings.trusted_networks) == ("none", ())


def test_a_trusted_proxy_without_its_network_is_refused() -> None:
    with pytest.raises(ValueError, match="CLAUSECHECK_TRUSTED_NETWORKS"):
        Settings(trusted_proxy="cloudflare")


GOOGLE = {"auth_provider": "google", "site_address": ":80", "jwt_secret": "s" * 40}


def test_a_public_site_must_use_https_for_sign_in_and_origins() -> None:
    with pytest.raises(ValueError, match="https"):
        Settings.model_validate(GOOGLE | {"google_redirect_uri": "http://x.example/cb"})
    with pytest.raises(ValueError, match="https"):
        Settings.model_validate(
            GOOGLE
            | {
                "google_redirect_uri": "https://x.example/cb",
                "allowed_origins": ("http://x.example",),
            }
        )


def test_https_urls_pass_on_a_public_site_and_localhost_may_use_http() -> None:
    https = {
        "google_redirect_uri": "https://x.example/cb",
        "allowed_origins": ("https://x.example",),
    }
    assert Settings.model_validate(GOOGLE | https).site_address == ":80"
    assert (
        Settings.model_validate({**GOOGLE, "site_address": "localhost"}).auth_provider == "google"
    )
