"""Provider adapters against a stubbed HTTP transport: no network."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx
import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.ocr import FakeOCR
from adapters.fallback_ocr import FallbackOCR
from adapters.providers.cloudflare import CloudflareEmbedder, CloudflareReranker
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM, DeepSeekOCR
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from ports.errors import BudgetExceededError, PortError
from ports.llm_client import ChatMessage, ToolCall, ToolSpec

Handler = Callable[[httpx.Request], httpx.Response]
PRICE = TokenPrice(input=1.0, output=2.0, peak_multiplier=2.0)
# A Tuesday inside and outside the peak window.
PEAK = datetime(2026, 12, 8, 7, tzinfo=UTC)
OFF_PEAK = datetime(2026, 12, 8, 20, tzinfo=UTC)


def _meter(ledger: Path | None = None, now: datetime = OFF_PEAK) -> UsageMeter:
    return UsageMeter(FixedClock(now), Caps(0.5, 1.5, 10_000), ledger)


def _http(handler: Handler) -> ProviderHttp:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return ProviderHttp(client, backoff_s=0)


def _embedder(handler: Handler, meter: UsageMeter) -> CloudflareEmbedder:
    return CloudflareEmbedder(
        _http(handler),
        meter,
        base_url="http://cf/ai",
        model_id="@cf/m",
        dim=2,
        neurons_per_mtok=1000,
        usd_per_mtok=1.0,
    )


def _chat(handler: Handler, meter: UsageMeter, now: datetime = OFF_PEAK) -> DeepSeekChat:
    return DeepSeekChat(
        _http(handler),
        meter,
        FixedClock(now),
        base_url="http://ds",
        model_id="m",
        price=PRICE,
        max_output_tokens=9,
    )


def _reply(finish_reason: str = "stop") -> httpx.Response:
    choice = {"message": {"content": "ok"}, "finish_reason": finish_reason}
    usage = {"prompt_tokens": 1_000, "completion_tokens": 500}
    return httpx.Response(200, json={"choices": [choice], "usage": usage})


async def test_embedder_records_the_reported_tokens_and_neurons() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://cf/ai/run/@cf/m"
        assert json.loads(request.content) == {"text": ["a"]}
        meta = {"cost_metric_value_1": 7, "neurons": 0.5}
        return httpx.Response(200, json={"result": {"data": [[1, 0]], "meta": meta}})

    meter = _meter()
    assert await _embedder(handler, meter).embed_query("a") == [1, 0]
    assert (meter.run.input_tokens, meter.run.neurons) == (7, 0.5)


async def test_embedder_does_not_call_past_the_neuron_quota() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not be called")

    meter = _meter()
    meter.record(input_tokens=0, cost_usd=0, neurons=10_000)
    with pytest.raises(BudgetExceededError):
        await _embedder(handler, meter).embed_query("a" * 100)


async def test_rate_limit_is_retried_a_bounded_number_of_times() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, text="slow down")

    with pytest.raises(PortError, match="429"):
        await _embedder(handler, _meter()).embed_query("a")
    assert calls == 3


@pytest.mark.parametrize(("now", "cost"), [(OFF_PEAK, 0.002), (PEAK, 0.004)])
async def test_chat_cost_follows_the_peak_window(now: datetime, cost: float) -> None:
    llm = DeepSeekLLM(_chat(lambda _: _reply(), _meter(now=now), now))
    response = await llm.complete([ChatMessage(role="user", content="hỏi")])
    assert response.cost_usd == pytest.approx(cost)


async def test_truncated_answer_is_an_error_but_still_counted() -> None:
    meter = _meter()
    llm = DeepSeekLLM(_chat(lambda _: _reply("length"), meter))
    with pytest.raises(PortError, match="length"):
        await llm.complete([ChatMessage(role="user", content="hỏi")])
    assert meter.run.cost_usd > 0


async def test_session_cap_holds_across_runs(tmp_path: Path) -> None:
    ledger = tmp_path / "usage.json"
    _meter(ledger).record(input_tokens=0, cost_usd=1.5)
    with pytest.raises(BudgetExceededError, match="session"):
        _meter(ledger).check(usd=0.01)


async def test_ocr_sends_the_image_inline() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert b"data:image/png;base64,eA==" in request.content
        return _reply()

    pages = await DeepSeekOCR(_chat(handler, _meter())).extract(b"x", "image/png")
    assert [p.text for p in pages] == ["ok"]


async def test_ocr_falls_back_when_the_provider_fails() -> None:
    primary = DeepSeekOCR(_chat(lambda _: httpx.Response(401), _meter()))
    pages = await FallbackOCR(primary, FakeOCR()).extract(b"x", "image/png")
    assert [p.text for p in pages] == ["x"]


async def test_reranker_merges_batches_into_one_ranking() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        contexts = json.loads(request.content)["contexts"]
        scores = [{"id": i, "score": float(c["text"])} for i, c in enumerate(contexts)]
        meta = {"cost_metric_value_1": 1, "neurons": 0.1}
        return httpx.Response(200, json={"result": {"response": scores[::-1], "meta": meta}})

    meter = _meter()
    reranker = CloudflareReranker(
        _http(handler),
        meter,
        base_url="http://cf/ai",
        model_id="@cf/r",
        neurons_per_mtok=1,
        usd_per_mtok=1,
    )
    ranked = await reranker.rerank("q", [str(i) for i in range(120)], top_n=3)
    assert [r.index for r in ranked] == [119, 118, 117]
    assert meter.run.requests == 3


async def test_tool_calls_use_the_openai_shape_both_ways() -> None:
    called = {"id": "c2", "type": "function", "function": {"name": "f", "arguments": "{}"}}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["tools"][0]["function"]["name"] == "f"
        assert "tool_choice" not in body
        assert body["messages"][0]["tool_calls"][0]["id"] == "c1"
        assert body["messages"][1] == {"role": "tool", "content": "r", "tool_call_id": "c1"}
        choice = {"message": {"content": "", "tool_calls": [called]}}
        usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return httpx.Response(200, json={"choices": [choice], "usage": usage})

    history = [
        ChatMessage(role="assistant", content="", tool_calls=(ToolCall("c1", "f", "{}"),)),
        ChatMessage(role="tool", content="r", tool_call_id="c1"),
    ]
    llm = DeepSeekLLM(_chat(handler, _meter()))
    response = await llm.choose_tools(history, [ToolSpec("f", "d", {"type": "object"})])
    assert response.tool_calls == (ToolCall("c2", "f", "{}"),)


@pytest.mark.parametrize("effort", [None, "none", "low"])
async def test_reasoning_effort_is_sent_only_with_tools_and_only_when_set(
    effort: Literal["none", "low"] | None,
) -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        usage = {"prompt_tokens": 1, "completion_tokens": 1}
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "ok"}}], "usage": usage}
        )

    chat = DeepSeekChat(
        _http(handler),
        _meter(),
        FixedClock(OFF_PEAK),
        base_url="http://ds",
        model_id="m",
        price=PRICE,
        max_output_tokens=9,
        tool_step_reasoning=effort,
    )
    llm = DeepSeekLLM(chat)
    await llm.choose_tools([ChatMessage(role="user", content="q")], [ToolSpec("f", "d", {})])
    await llm.complete([ChatMessage(role="user", content="q")])
    with_tools, without_tools = seen
    assert with_tools.get("reasoning_effort") == effort
    assert "reasoning_effort" not in without_tools
