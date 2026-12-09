"""Shared HTTP client of the providers: timeout and bounded retry."""

import asyncio
from collections.abc import AsyncIterator

import httpx
from pydantic import BaseModel, ValidationError

from ports.errors import PortError

RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
ERROR_BODY_CHARS = 300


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
        failure = ""
        for attempt in range(self._max_retries + 1):
            if attempt:
                await asyncio.sleep(self._backoff_s * 2 ** (attempt - 1))
            try:
                response = await self._client.post(url, json=body)
            except httpx.TransportError as exc:
                failure = type(exc).__name__
                continue
            if response.is_success:
                return response
            failure = f"HTTP {response.status_code}: {response.text[:ERROR_BODY_CHARS]}"
            if response.status_code not in RETRYABLE_STATUS:
                break
        raise PortError(f"provider request failed: {failure}")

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
