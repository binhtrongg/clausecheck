"""Contract tests shared by every LLMClient adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import httpx
import pytest

from adapters.fakes.llm import ScriptedLLM
from adapters.providers.chat_completions import ChatCompletionsLLM
from adapters.providers.http import ProviderHttp
from ports.llm_client import ChatMessage, LLMClient, ToolCall, ToolLLMClient, ToolSpec

ADAPTERS: list[Callable[[], ToolLLMClient]] = [lambda: ScriptedLLM(replies=["Theo Điều 25"])]


def _chat_completions() -> LLMClient:
    reply = {"choices": [{"message": {"content": "Theo Điều 25"}}]}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=reply))
    http = ProviderHttp(httpx.AsyncClient(transport=transport), max_retries=0)
    return ChatCompletionsLLM(http, base_url="http://127.0.0.1:1/v1", model_id="m")


# Adapters that only complete text (no tool choice).
TEXT_ADAPTERS: list[Callable[[], LLMClient]] = [*ADAPTERS, _chat_completions]


@pytest.fixture(params=TEXT_ADAPTERS, ids=["scripted", "chat_completions"])
def text_llm(request: pytest.FixtureRequest) -> LLMClient:
    factory: Callable[[], LLMClient] = request.param
    return factory()


@pytest.fixture(params=ADAPTERS, ids=["scripted"])
def llm(request: pytest.FixtureRequest) -> ToolLLMClient:
    factory: Callable[[], ToolLLMClient] = request.param
    return factory()


async def test_complete_returns_text_and_token_counts(text_llm: LLMClient) -> None:
    resp = await text_llm.complete([ChatMessage(role="user", content="hỏi về thử việc")])
    assert isinstance(resp.text, str) and resp.text
    assert resp.input_tokens >= 0
    assert resp.output_tokens >= 0


async def test_choose_tools_may_answer_with_text(llm: ToolLLMClient) -> None:
    spec = ToolSpec(name="search_law", description="tìm", parameters={"type": "object"})
    resp = await llm.choose_tools([ChatMessage(role="user", content="hỏi")], [spec])
    assert resp.text or resp.tool_calls


async def test_scripted_tool_calls_are_returned() -> None:
    call = ToolCall(id="c1", name="search_law", arguments="{}")
    llm = ScriptedLLM(replies=[(call,)])
    resp = await llm.choose_tools([ChatMessage(role="user", content="hỏi")], [])
    assert resp.tool_calls == (call,)
