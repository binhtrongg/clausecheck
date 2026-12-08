"""Shared HTTP client of the providers: timeout and bounded retry."""

import asyncio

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
