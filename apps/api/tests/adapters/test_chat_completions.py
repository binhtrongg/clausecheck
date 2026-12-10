"""The chat/completions adapter and the error types the judge run relies on."""

import json
from collections.abc import Callable

import httpx
import pytest

from adapters.providers.chat_completions import ChatCompletionsLLM
from adapters.providers.http import ProviderHttp
from ports.errors import PortError, ProviderBusyError, RateLimitedError
from ports.llm_client import ChatMessage

MESSAGES = [ChatMessage(role="system", content="s"), ChatMessage(role="user", content="u")]
Handler = Callable[[httpx.Request], httpx.Response]


def _llm(handler: Handler) -> ChatCompletionsLLM:
    http = ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(handler)), max_retries=0)
    return ChatCompletionsLLM(http, base_url="http://127.0.0.1:1/v1/", model_id="m")


def _reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


async def test_only_the_model_and_messages_are_sent() -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return _reply("ok")

    response = await _llm(handler).complete(MESSAGES)

    assert str(sent[0].url) == "http://127.0.0.1:1/v1/chat/completions"
    assert set(json.loads(sent[0].content)) == {"model", "messages"}
    assert (response.text, response.cost_usd, response.input_tokens) == ("ok", None, 0)


async def test_a_code_fence_around_the_whole_reply_is_removed() -> None:
    response = await _llm(lambda r: _reply('```json\n{"a": 1}\n```')).complete(MESSAGES)

    assert response.text == '{"a": 1}'


async def test_a_429_carries_retry_after_and_is_not_retried() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "42"})

    with pytest.raises(RateLimitedError) as caught:
        await _llm(handler).complete(MESSAGES)

    assert caught.value.retry_after == 42
    assert len(calls) == 1


@pytest.mark.parametrize("status", [502, 503])
async def test_a_gateway_fault_is_passing(status: int) -> None:
    with pytest.raises(ProviderBusyError):
        await _llm(lambda r: httpx.Response(status)).complete(MESSAGES)


async def test_a_timeout_is_passing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ProviderBusyError):
        await _llm(handler).complete(MESSAGES)


async def test_a_bad_request_is_not_passing() -> None:
    with pytest.raises(PortError) as caught:
        await _llm(lambda r: httpx.Response(400)).complete(MESSAGES)

    assert not isinstance(caught.value, ProviderBusyError)
