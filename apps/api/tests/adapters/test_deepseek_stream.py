"""DeepSeek streaming against a stubbed transport: lines in, text pieces and cost out."""

import json
import logging
from collections.abc import AsyncGenerator, Callable
from datetime import UTC, datetime

import httpx
import pytest

from adapters.fakes.clock import FixedClock
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM, TokenEstimate
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from app.config import Settings
from ports.errors import BudgetExceededError, OutputTruncatedError, PortError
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


def llm(handler: Handler, meter: UsageMeter, estimate: TokenEstimate | None = None) -> DeepSeekLLM:
    http = ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(handler)), backoff_s=0)
    chat = DeepSeekChat(
        http,
        meter,
        FixedClock(NOW),
        base_url="http://ds",
        model_id="m",
        price=PRICE,
        max_output_tokens=9,
        estimate=estimate or TokenEstimate(),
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


def sse(delta: dict[str, object], finish: str | None = None, usage: object = None) -> str:
    choice = {"index": 0, "delta": delta, "finish_reason": finish}
    return "data: " + json.dumps(
        {"id": "1", "choices": [choice], "usage": usage}, ensure_ascii=False
    )


SAMPLE = "\n".join(
    [
        ": keep-alive",
        "",
        sse({"role": "assistant", "content": ""}),
        "",
        "event: ping",
        "id: 7",
        sse({"content": "Thử "}).replace("data: ", "data:"),  # no space after the colon
        ": keep-alive",
        "",
        sse({}),  # no content at all
        "",
        sse({"content": None}),
        "",
        sse({"content": "việc"}),
        "",
        sse({"content": ""}, "stop", {"prompt_tokens": 7, "completion_tokens": 11}),
        "",
        "data: [DONE]",
        "",
    ]
)


async def test_comments_blank_lines_and_chunks_without_text_are_skipped() -> None:
    usage_meter = meter()
    pieces = await collect(llm(lambda request: httpx.Response(200, text=SAMPLE), usage_meter))
    assert [p.text for p in pieces if isinstance(p, TextChunk)] == ["Thử ", "việc"]
    end = pieces[-1]
    assert isinstance(end, StreamEnd) and (end.input_tokens, end.output_tokens) == (7, 11)
    assert usage_meter.run.estimated_requests == 0


async def test_a_usage_only_last_chunk_with_no_choices_is_read() -> None:
    rows = [
        chunk("ok"),
        chunk("", "stop"),
        'data: {"choices":[],"usage":' + json.dumps(USAGE) + "}",
    ]
    pieces = await collect(llm(lines([*rows, "data: [DONE]"]), meter()))
    end = pieces[-1]
    assert isinstance(end, StreamEnd) and end.output_tokens == 500


async def test_a_clean_stream_without_usage_is_charged_an_estimate_and_says_so() -> None:
    usage_meter = meter()
    rows = [chunk("a" * 10), chunk("", "stop"), "data: [DONE]"]
    pieces = await collect(llm(lines(rows), usage_meter))
    end = pieces[-1]
    # The prompt is 3 characters and the answer 10: at 2.3 characters per token, rounded up,
    # and the output also times the reasoning factor 2.63.
    assert isinstance(end, StreamEnd) and (end.input_tokens, end.output_tokens) == (2, 12)
    assert usage_meter.run.estimated_requests == 1
    assert usage_meter.run.cost_usd == pytest.approx((2 * 1.0 + 12 * 2.0) / 1_000_000)


async def test_a_stream_that_breaks_off_is_charged_an_estimate_for_what_was_sent() -> None:
    usage_meter = meter()
    with pytest.raises(PortError):
        await collect(llm(lines([chunk("b" * 30)]), usage_meter))  # no finish, no [DONE]
    assert (usage_meter.run.input_tokens, usage_meter.run.output_tokens) == (2, 35)
    assert usage_meter.run.estimated_requests == 1


async def test_a_client_that_cancels_is_charged_an_estimate_for_what_it_got() -> None:
    usage_meter = meter()
    rows = [chunk("c" * 6), chunk("c" * 6), chunk("", "stop", USAGE), "data: [DONE]"]
    stream = llm(lines(rows), usage_meter).stream(ASK)
    assert isinstance(stream, AsyncGenerator)
    first = await anext(stream)
    assert isinstance(first, TextChunk)
    await stream.aclose()  # what a disconnected client does
    assert (usage_meter.run.input_tokens, usage_meter.run.output_tokens) == (2, 7)
    assert usage_meter.run.estimated_requests == 1


async def test_the_estimate_counts_toward_the_caps() -> None:
    usage_meter = UsageMeter(FixedClock(NOW), Caps(0.5, 1.5, 10_000), None)
    with pytest.raises(PortError):
        await collect(llm(lines([chunk("d" * 3_000_000)]), usage_meter))
    assert usage_meter.session_usd > 0


async def test_the_log_compares_the_estimate_with_the_counted_tokens(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    await collect(llm(lines(GOOD), meter()))
    line = next(r.message for r in caplog.records if "estimated" in r.message)
    # "Thử việc 60 ngày" is 16 characters: 7 tokens at 2.3, 19 with the reasoning factor.
    assert "estimated 2 in, 19 out; counted 1000 in, 500 out" in line
    assert "Thử" not in caplog.text  # numbers only, never the text


def test_the_default_factor_is_the_one_for_vietnamese_with_diacritics() -> None:
    settings = Settings()
    assert (settings.llm_chars_per_token, settings.llm_output_chars_per_token) == (2.3, 2.3)
    assert settings.llm_reasoning_token_factor == 2.63


async def test_input_output_and_reasoning_factors_are_set_apart() -> None:
    rows = [chunk("a" * 10), chunk("", "stop"), "data: [DONE]"]
    figures = TokenEstimate(
        input_chars_per_token=1.0, output_chars_per_token=2.0, reasoning_factor=3.0
    )
    end = (await collect(llm(lines(rows), meter(), figures)))[-1]
    # Prompt: 3 characters / 1.0. Output: 10 characters / 2.0, and three times that.
    assert isinstance(end, StreamEnd) and (end.input_tokens, end.output_tokens) == (3, 15)


async def test_a_stream_cut_at_the_output_limit_is_its_own_error() -> None:
    rows = [chunk("cắt", "length", USAGE), "data: [DONE]"]
    with pytest.raises(OutputTruncatedError):
        await collect(llm(lines(rows), meter()))
