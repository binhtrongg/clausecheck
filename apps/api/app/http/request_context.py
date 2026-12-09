"""Give every request an id, return it in a header, and log how it ended (never its content)."""

import logging
import re
import time
import uuid
from contextvars import ContextVar

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.access")

REQUEST_ID_HEADER = "x-request-id"
# A client may bring its own id for tracing, but only a harmless one.
_ACCEPTED_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_request_id: ContextVar[str] = ContextVar("request_id", default="-")


def current_request_id() -> str:
    return _request_id.get()


def _choose_id(headers: Headers) -> str:
    offered = headers.get(REQUEST_ID_HEADER, "")
    return offered if _ACCEPTED_ID.match(offered) else f"req_{uuid.uuid4().hex[:16]}"


class RequestContextMiddleware:
    """Pure ASGI, so that streaming responses are not buffered."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        request_id = _choose_id(Headers(scope=scope))
        token = _request_id.set(request_id)
        status = 500
        started = time.monotonic()

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self._app(scope, receive, send_with_id)
        finally:
            # `route` is filled in by the router while the request runs.
            route = scope.get("route")
            logger.info(
                "request",
                extra={
                    "http_method": scope["method"],
                    "http_route": getattr(route, "path", "unmatched"),
                    "http_status": status,
                    "duration_ms": int((time.monotonic() - started) * 1000),
                },
            )
            _request_id.reset(token)
