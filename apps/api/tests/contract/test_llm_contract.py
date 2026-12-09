"""Contract tests shared by every LLMClient adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.llm import ScriptedLLM
from ports.llm_client import ChatMessage, ToolCall, ToolLLMClient, ToolSpec

ADAPTERS: list[Callable[[], ToolLLMClient]] = [lambda: ScriptedLLM(replies=["Theo Điều 25"])]


@pytest.fixture(params=ADAPTERS, ids=["scripted"])
def llm(request: pytest.FixtureRequest) -> ToolLLMClient:
    factory: Callable[[], ToolLLMClient] = request.param
    return factory()


async def test_complete_returns_text_and_token_counts(llm: ToolLLMClient) -> None:
    resp = await llm.complete([ChatMessage(role="user", content="hỏi về thử việc")])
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
