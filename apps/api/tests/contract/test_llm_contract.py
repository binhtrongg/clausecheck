"""Contract tests shared by every LLMClient adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.llm import ScriptedLLM
from ports.llm_client import ChatMessage, LLMClient

ADAPTERS: list[Callable[[], LLMClient]] = [lambda: ScriptedLLM(replies=["Theo Điều 25"])]


@pytest.fixture(params=ADAPTERS, ids=["scripted"])
def llm(request: pytest.FixtureRequest) -> LLMClient:
    factory: Callable[[], LLMClient] = request.param
    return factory()


async def test_complete_returns_text_and_token_counts(llm: LLMClient) -> None:
    resp = await llm.complete([ChatMessage(role="user", content="hỏi về thử việc")])
    assert isinstance(resp.text, str) and resp.text
    assert resp.input_tokens >= 0
    assert resp.output_tokens >= 0
