"""Work out the caller's real network address behind the proxies we run.

The API is reached through Caddy, which sits on a private Docker network. Only a peer on that
network is believed when it names the caller in a header; anyone else's headers are ignored,
because anyone can send them. This replaces uvicorn's own proxy-header handling, which
overwrites the peer address and so leaves no way to tell who the peer was.
"""

from collections.abc import Sequence
from ipaddress import IPv4Network, IPv6Network, ip_address
from typing import Literal

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

TrustedProxy = Literal["none", "cloudflare"]
CLOUDFLARE_HEADER = "cf-connecting-ip"
FORWARDED_FOR_HEADER = "x-forwarded-for"
# uvicorn reports no port for an address it took from a header; so do we.
NO_PORT = 0

Network = IPv4Network | IPv6Network


def _parse(text: str) -> str | None:
    """The address in `text`, normalised, or None if it is not one."""
    try:
        return str(ip_address(text.strip()))
    except ValueError:
        return None


def _in(address: str, networks: Sequence[Network]) -> bool:
    parsed = ip_address(address)
    return any(parsed in network for network in networks)


def _forwarded_for(header: str, networks: Sequence[Network]) -> str | None:
    """The nearest address in X-Forwarded-For that is not one of our own proxies.

    The same rule as uvicorn's: read from the right, skip trusted proxies, and take the first
    address left over (the leftmost one if every hop is trusted).
    """
    hops = [hop for hop in (_parse(part) for part in header.split(",")) if hop is not None]
    for hop in reversed(hops):
        if not _in(hop, networks):
            return hop
    return hops[0] if hops else None


class ClientAddressMiddleware:
    """Pure ASGI. Sets `scope["client"]` to the caller's address when the peer is trusted."""

    def __init__(
        self, app: ASGIApp, networks: Sequence[Network], trusted_proxy: TrustedProxy = "none"
    ) -> None:
        self._app = app
        self._networks = tuple(networks)
        self._trusted_proxy = trusted_proxy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            address = self._caller(scope)
            if address is not None:
                scope["client"] = (address, NO_PORT)
        await self._app(scope, receive, send)

    def _caller(self, scope: Scope) -> str | None:
        client = scope.get("client")
        peer = _parse(client[0]) if client else None
        if peer is None or not _in(peer, self._networks):
            return None
        headers = Headers(scope=scope)
        if self._trusted_proxy == "cloudflare":
            named = _parse(headers.get(CLOUDFLARE_HEADER, ""))
            if named is not None:
                return named
        forwarded = headers.get(FORWARDED_FOR_HEADER)
        return _forwarded_for(forwarded, self._networks) if forwarded else None
