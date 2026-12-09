"""The caller's network address as the ASGI server reports it."""

from starlette.requests import HTTPConnection
from starlette.types import Scope

UNKNOWN_ADDRESS = "unknown"


def client_address(scope: Scope) -> str:
    """Behind a proxy this is the forwarded address only if uvicorn was told to trust it."""
    client = scope.get("client")
    return client[0] if client else UNKNOWN_ADDRESS


def request_address(connection: HTTPConnection) -> str:
    return client_address(connection.scope)
