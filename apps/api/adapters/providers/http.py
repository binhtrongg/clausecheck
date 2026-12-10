"""Shared HTTP client of the providers: timeout and bounded retry."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
from pydantic import BaseModel, ValidationError

from ports.errors import PortError, ProviderBusyError, RateLimitedError

RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
ERROR_BODY_CHARS = 300


def _retry_after(value: str | None) -> float | None:
    """The Retry-After header, given as seconds or as an HTTP date."""
    if value is None:
        return None
    if value.strip().isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except ValueError:
        return None
    return max(0.0, (when - datetime.now(UTC)).total_seconds()) if when.tzinfo else None


def _failure(response: httpx.Response) -> PortError:
    message = (
        f"provider request failed: HTTP {response.status_code}: {response.text[:ERROR_BODY_CHARS]}"
    )
    if response.status_code not in RETRYABLE_STATUS:
        return PortError(message)
    kind = RateLimitedError if response.status_code == 429 else ProviderBusyError
    return kind(message, _retry_after(response.headers.get("retry-after")))


class ProviderHttp:
    def __init__(
        self, client: httpx.AsyncClient, *, max_retries: int = 2, backoff_s: float = 1.0
    ) -> None:
        self._client = client
        self._max_retries = max_retries
        self._backoff_s = backoff_s

    async def post[Response: BaseModel](
        self, url: str, body: BaseModel, response_model: type[Response]
    ) -> Response:
        response = await self._send(url, body.model_dump(exclude_none=True))
        try:
            return response_model.model_validate_json(response.content)
        except ValidationError as exc:
            # The URL may hold an account id, so only the host is named.
            raise PortError(
                f"unexpected response from {response.url.host}: {response.text[:ERROR_BODY_CHARS]}"
            ) from exc

    async def _send(self, url: str, body: dict[str, object]) -> httpx.Response:
        failure = PortError("provider request failed")
        for attempt in range(self._max_retries + 1):
            if attempt:
                await asyncio.sleep(self._backoff_s * 2 ** (attempt - 1))
            try:
                response = await self._client.post(url, json=body)
            except httpx.TransportError as exc:
                failure = ProviderBusyError(f"provider request failed: {type(exc).__name__}")
                continue
            if response.is_success:
                return response
            failure = _failure(response)
            if response.status_code not in RETRYABLE_STATUS:
                break
        raise failure

    async def stream_lines(self, url: str, body: BaseModel) -> AsyncIterator[str]:
        """The lines of a streamed reply. Not retried: once text has gone out, a retry would
        repeat it, so a break is reported and the caller decides."""
        payload = body.model_dump(exclude_none=True)
        try:
            async with self._client.stream("POST", url, json=payload) as response:
                if not response.is_success:
                    detail = (await response.aread()).decode("utf-8", errors="replace")
                    raise PortError(
                        f"provider request failed: HTTP {response.status_code}: "
                        f"{detail[:ERROR_BODY_CHARS]}"
                    )
                async for line in response.aiter_lines():
                    yield line
        except httpx.TransportError as exc:
            raise PortError(f"provider stream broke: {type(exc).__name__}") from exc
