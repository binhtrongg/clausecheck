"""The caller's network address as the app sees it, after ClientAddressMiddleware."""

from starlette.requests import HTTPConnection
from starlette.types import Scope

UNKNOWN_ADDRESS = "unknown"


def client_address(scope: Scope) -> str:
    """Behind our own proxies this is the forwarded address, if their network is trusted."""
    client = scope.get("client")
    return client[0] if client else UNKNOWN_ADDRESS


def request_address(connection: HTTPConnection) -> str:
    return client_address(connection.scope)
