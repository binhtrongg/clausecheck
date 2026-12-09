"""DeepSeek streaming against a stubbed transport: lines in, text pieces and cost out."""

import json
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from adapters.fakes.clock import FixedClock
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from ports.errors import BudgetExceededError, PortError
from ports.llm_client import ChatMessage, StreamEnd, StreamingLLMClient, TextChunk

Handler = Callable[[httpx.Request], httpx.Response]
PRICE = TokenPrice(input=1.0, output=2.0, peak_multiplier=2.0)
NOW = datetime(2026, 12, 8, 20, tzinfo=UTC)
ASK = [ChatMessage(role="user", content="hỏi")]


def chunk(text: str | None, finish: str | None = None, usage: dict[str, int] | None = None) -> str:
    choice = {"index": 0, "delta": {"content": text}, "finish_reason": finish}
    return "data: " + json.dumps({"id": "x", "choices": [choice], "usage": usage})


USAGE = {"prompt_tokens": 1_000, "completion_tokens": 500, "total_tokens": 1_500}
GOOD = [
    chunk("Thử việc "),
    "",
    ": keep-alive",
    chunk("60 ngày"),
    chunk("", "stop", USAGE),
    "data: [DONE]",
    "",
]


def llm(handler: Handler, meter: UsageMeter) -> DeepSeekLLM:
    http = ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(handler)), backoff_s=0)
    chat = DeepSeekChat(
        http,
        meter,
        FixedClock(NOW),
        base_url="http://ds",
        model_id="m",
        price=PRICE,
        max_output_tokens=9,
    )
    return DeepSeekLLM(chat)


def meter() -> UsageMeter:
    return UsageMeter(FixedClock(NOW), Caps(0.5, 1.5, 10_000), None)


def lines(rows: list[str], status: int = 200) -> Handler:
    return lambda request: httpx.Response(status, text="\n".join(rows) + "\n")


async def collect(client: DeepSeekLLM) -> list[TextChunk | StreamEnd]:
    return [piece async for piece in client.stream(ASK)]


async def test_text_arrives_in_pieces_and_the_usage_is_counted_once() -> None:
    usage_meter = meter()
    client = llm(lines(GOOD), usage_meter)
    assert isinstance(client, StreamingLLMClient)
    pieces = await collect(client)
    assert [p.text for p in pieces if isinstance(p, TextChunk)] == ["Thử việc ", "60 ngày"]
    end = pieces[-1]
    assert isinstance(end, StreamEnd) and (end.input_tokens, end.output_tokens) == (1_000, 500)
    assert end.cost_usd == pytest.approx(0.002)  # 1000 x 1.0 + 500 x 2.0, per million
    assert usage_meter.run.requests == 1 and usage_meter.run.output_tokens == 500


async def test_the_request_asks_for_a_stream_with_usage() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, text="\n".join(GOOD))

    await collect(llm(handler, meter()))
    assert seen[0]["stream"] is True
    assert seen[0]["stream_options"] == {"include_usage": True}


@pytest.mark.parametrize(
    "rows",
    [
        [chunk("cắt", "length", USAGE), "data: [DONE]"],  # cut off by max_tokens
        [chunk("cắt", "content_filter", USAGE), "data: [DONE]"],
        [chunk("chưa hết")],  # the connection ended without a finish or [DONE]
        [chunk("x", "stop"), "data: [DONE]"],  # no usage
        ["data: {not json"],
    ],
)
async def test_a_stream_that_does_not_finish_cleanly_is_an_error_after_its_text(
    rows: list[str],
) -> None:
    with pytest.raises(PortError):
        await collect(llm(lines(rows), meter()))


async def test_the_cost_of_a_stream_that_finished_is_counted_even_if_it_is_cut_off() -> None:
    usage_meter = meter()
    with pytest.raises(PortError):
        await collect(llm(lines([chunk("cắt", "length", USAGE), "data: [DONE]"]), usage_meter))
    assert usage_meter.run.cost_usd == pytest.approx(0.002)


async def test_an_http_error_is_a_port_error_and_is_not_retried() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503, text="busy")

    with pytest.raises(PortError, match="503"):
        await collect(llm(handler, meter()))
    assert calls == [1]


async def test_a_dropped_connection_is_a_port_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(PortError, match="ConnectError"):
        await collect(llm(handler, meter()))


async def test_the_budget_cap_stops_a_stream_before_it_starts() -> None:
    capped = UsageMeter(FixedClock(NOW), Caps(0.0, 1.5, 10_000), None)
    capped.record(input_tokens=1, cost_usd=0.001)
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, text="\n".join(GOOD))

    with pytest.raises(BudgetExceededError):
        await collect(llm(handler, capped))
    assert calls == []
