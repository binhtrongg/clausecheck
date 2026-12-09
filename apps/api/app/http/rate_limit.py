"""Fixed-window request limits per key, in memory: one API process (docs/BACKEND.md)."""

import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.http.client import client_address
from app.http.errors import error_response

TOO_MANY = 429
WINDOW_SECONDS = 60.0
# Old windows are dropped when the table grows past this, so memory stays bounded.
MAX_TRACKED_KEYS = 10_000


@dataclass(frozen=True)
class RateRule:
    """At most `limit` requests per minute for each IP, and for each cookie if one is named."""

    path_prefix: str
    per_ip: int
    per_cookie: int | None = None
    cookies: tuple[str, ...] = ()
    methods: tuple[str, ...] = ("GET", "POST")


class FixedWindowCounter:
    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._windows: dict[str, tuple[float, int]] = defaultdict(lambda: (0.0, 0))

    def allow(self, key: str, limit: int) -> bool:
        now = self._now()
        started, count = self._windows[key]
        if now - started >= WINDOW_SECONDS:
            self._prune(now)
            started, count = now, 0
        self._windows[key] = (started, count + 1)
        return count < limit

    def _prune(self, now: float) -> None:
        if len(self._windows) < MAX_TRACKED_KEYS:
            return
        stale = [k for k, (start, _) in self._windows.items() if now - start >= WINDOW_SECONDS]
        for key in stale:
            del self._windows[key]


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        rules: tuple[RateRule, ...],
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._app = app
        self._rules = rules
        self._counter = FixedWindowCounter(now)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self._refuses(scope):
            await error_response(TOO_MANY, "rate_limited")(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _refuses(self, scope: Scope) -> bool:
        for rule in self._rules:
            if (
                not scope["path"].startswith(rule.path_prefix)
                or scope["method"] not in rule.methods
            ):
                continue
            if not self._within(scope, rule):
                return True
        return False

    def _within(self, scope: Scope, rule: RateRule) -> bool:
        key = f"{rule.path_prefix}|ip|{client_address(scope)}"
        allowed = self._counter.allow(key, rule.per_ip)
        if rule.per_cookie is None:
            return allowed
        cookies = _cookies(Headers(scope=scope).get("cookie", ""))
        for name in rule.cookies:
            value = cookies.get(name)
            if value:
                cookie_key = f"{rule.path_prefix}|{name}|{value}"
                allowed = self._counter.allow(cookie_key, rule.per_cookie) and allowed
        return allowed


def _cookies(header: str) -> dict[str, str]:
    pairs = (part.strip().partition("=") for part in header.split(";"))
    return {name: value for name, _, value in pairs if name}
