"""Prompt cache counts of DeepSeek: read, priced, metered and logged. No service is called."""

import json
import logging
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from adapters.fakes.clock import FixedClock
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from app.config import Settings
from app.providers import deepseek_price
from ports.llm_client import ChatMessage, StreamEnd
from ports.usage_meter import LlmCall
from tests.adapters.test_providers import OFF_PEAK, PEAK

PRICE = TokenPrice(input=1.0, output=2.0, peak_multiplier=2.0, cache_hit_input=0.1)
CACHED = {"prompt_cache_hit_tokens": 600, "prompt_cache_miss_tokens": 400}
TOKENS = {"prompt_tokens": 1_000, "completion_tokens": 500}
MESSAGES = [ChatMessage("user", "hỏi")]
# 400 missed at 1.0, 600 cached at 0.1 and 500 out at 2.0, per million.
CACHED_COST = 0.00146
UNCACHED_COST = 0.002


def _llm(response: httpx.Response, meter: UsageMeter, price: TokenPrice = PRICE) -> DeepSeekLLM:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response))
    chat = DeepSeekChat(
        ProviderHttp(client, backoff_s=0),
        meter,
        FixedClock(OFF_PEAK),
        base_url="http://ds",
        model_id="m",
        price=price,
        max_output_tokens=9,
    )
    return DeepSeekLLM(chat)


def _meter(ledger: Path | None = None) -> UsageMeter:
    return UsageMeter(FixedClock(OFF_PEAK), Caps(0.5, 1.5, 10_000), ledger)


def _whole(usage: dict[str, int]) -> httpx.Response:
    choice = {"message": {"content": "ok"}, "finish_reason": "stop"}
    return httpx.Response(200, json={"choices": [choice], "usage": usage})


def _streamed(usage: dict[str, int]) -> httpx.Response:
    choice = {"delta": {"content": "ok"}, "finish_reason": "stop"}
    chunk = json.dumps({"choices": [choice], "usage": usage})
    return httpx.Response(200, text=f"data: {chunk}\n\ndata: [DONE]\n\n")


async def _call(streaming: bool, usage: dict[str, int], meter: UsageMeter) -> float | None:
    if not streaming:
        return (await _llm(_whole(usage), meter).complete(MESSAGES)).cost_usd
    pieces = [piece async for piece in _llm(_streamed(usage), meter).stream(MESSAGES)]
    end = pieces[-1]
    assert isinstance(end, StreamEnd)
    return end.cost_usd


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize(
    ("extra", "hits", "cost"),
    [
        (CACHED, 600, CACHED_COST),
        ({}, 0, UNCACHED_COST),
        ({"prompt_cache_hit_tokens": 600}, 0, UNCACHED_COST),
    ],
    ids=["both counts", "no counts", "one count"],
)
async def test_the_call_is_priced_metered_and_logged_by_cache_outcome(
    streaming: bool,
    extra: dict[str, int],
    hits: int,
    cost: float,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    meter = _meter()
    assert await _call(streaming, TOKENS | extra, meter) == pytest.approx(cost)
    assert meter.run.llm_calls == [LlmCall(1_000, 500, hits)]
    assert (meter.run.cache_hit_tokens, meter.run.cache_miss_tokens) == (hits, 1_000 - hits)
    assert f"llm call input=1000 cache_hit={hits} cache_miss={1_000 - hits}" in caplog.text


def test_the_peak_multiplier_covers_cached_input_too() -> None:
    price = deepseek_price(Settings())
    peak = price.multiplier(PEAK)
    assert price.cost(1_000_000, 0, peak, 1_000_000) == pytest.approx(0.006)
    assert price.cost(1_000_000, 0, 1.0, 1_000_000) == pytest.approx(0.003)


async def test_a_ledger_written_before_the_cache_counts_still_loads(tmp_path: Path) -> None:
    ledger = tmp_path / "usage.json"
    old = {"session_usd": 0.1, "neuron_day": "2026-12-08", "neurons": 5.0, "day_usd": 0.02}
    ledger.write_text(json.dumps(old), encoding="utf-8")
    meter = _meter(ledger)
    assert (meter.session_usd, meter.usd_today()) == (0.1, 0.02)
    await _call(False, TOKENS | CACHED, meter)
    saved = json.loads(ledger.read_text(encoding="utf-8"))
    assert (saved["cache_hit_tokens"], saved["cache_miss_tokens"]) == (600, 400)
    # Other spending of the day keeps the counts; a new day starts them again.
    meter.record(input_tokens=1, cost_usd=0.0)
    assert json.loads(ledger.read_text(encoding="utf-8"))["cache_hit_tokens"] == 600
    tomorrow = FixedClock(OFF_PEAK + timedelta(days=1))
    UsageMeter(tomorrow, meter.caps, ledger).record(input_tokens=1, cost_usd=0.0)
    assert json.loads(ledger.read_text(encoding="utf-8"))["cache_hit_tokens"] == 0
