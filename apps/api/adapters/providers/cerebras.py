"""LLMClient adapter for Cerebras chat completions, paced for its low request limit."""

import asyncio
import time
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import UsageMeter
from ports.errors import PortError
from ports.llm_client import ChatMessage, LLMResponse

# Pessimistic for Vietnamese, used only to bound the cost of the next call.
CHARS_PER_TOKEN = 2


class _Message(BaseModel):
    role: str
    content: str


class _ResponseFormat(BaseModel):
    type: Literal["json_object"] = "json_object"


class _Request(BaseModel):
    model: str
    messages: list[_Message]
    max_completion_tokens: int
    temperature: float = 0.0
    response_format: _ResponseFormat | None = None


class _ReplyMessage(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    message: _ReplyMessage
    finish_reason: str | None = None


class _Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class _Response(BaseModel):
    choices: list[_Choice]
    usage: _Usage


class CerebrasLLM:
    def __init__(
        self,
        http: ProviderHttp,
        meter: UsageMeter,
        *,
        base_url: str,
        model_id: str,
        price: TokenPrice,
        max_output_tokens: int,
        min_interval_s: float,
        json_output: bool = False,
    ) -> None:
        self._http = http
        self._meter = meter
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self.model_id = model_id
        self._price = price
        self._max_tokens = max_output_tokens
        self._min_interval_s = min_interval_s
        self._format = _ResponseFormat() if json_output else None
        # One request at a time, spaced out to stay under the per-minute limit.
        self._lock = asyncio.Lock()
        self._last_start: float | None = None

    async def _wait_for_turn(self) -> None:
        if self._last_start is not None:
            wait = self._min_interval_s - (time.monotonic() - self._last_start)
            if wait > 0:
                await asyncio.sleep(wait)
        self._last_start = time.monotonic()

    async def complete(self, messages: Sequence[ChatMessage]) -> LLMResponse:
        request = _Request(
            model=self.model_id,
            messages=[_Message(role=m.role, content=m.content) for m in messages],
            max_completion_tokens=self._max_tokens,
            response_format=self._format,
        )
        # Refuse up front if even a full-length reply could break the cap.
        chars = sum(len(m.content) for m in messages)
        worst = self._price.cost(chars // CHARS_PER_TOKEN, self._max_tokens, 1.0)
        async with self._lock:
            self._meter.check(usd=worst)
            await self._wait_for_turn()
            response = await self._http.post(self._url, request, _Response)
        usage = response.usage
        cost = self._price.cost(usage.prompt_tokens, usage.completion_tokens, 1.0)
        self._meter.record(
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=cost,
        )
        choice = response.choices[0] if response.choices else None
        if choice is None or not choice.message.content or choice.finish_reason == "length":
            reason = choice.finish_reason if choice else "no choices"
            raise PortError(f"{self.model_id} gave no complete text (finish_reason={reason})")
        return LLMResponse(
            text=choice.message.content,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=cost,
        )
