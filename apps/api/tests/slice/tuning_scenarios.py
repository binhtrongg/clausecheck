"""Fixed runs of the shipping_v2 agent with fake adapters, recorded in a comparable form.

`tests/slice/fixtures/tuning_baseline.json` was written by this module run on `main` before the
token and latency flags existed, so that "every flag off" can be held to the same output:
    python -m tests.slice.tuning_scenarios > tests/slice/fixtures/tuning_baseline.json
It uses only what both sides have. Long strings are kept as a hash and a length.
"""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from typing import NotRequired, TypedDict

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import Reply, ScriptedLLM
from app.composition import build_container
from app.config import Settings
from events.emitter import RunEmitter
from ingestion.index.law_index import index_law
from ports.llm_client import ChatMessage, LLMResponse, StreamPiece, ToolCall, ToolSpec

LONG = 80


class Message(TypedDict):
    role: str
    # The text, or its hash and length when long.
    content: str | dict[str, str | int]
    tool_calls: list[object]
    tool_call_id: str | None


class Sent(TypedDict):
    """One request the fake model got: a tool choice with its tools, or a streamed answer."""

    choose: NotRequired[list[Message]]
    tools: NotRequired[list[list[object]]]
    stream: NotRequired[list[Message]]


class Recorded(TypedDict):
    sent: list[Sent]
    events: list[dict[str, object]]
    stop_reason: str
    planner_calls: int
    tool_calls: list[list[object]]
    articles: list[int]


def call(number: int, name: str, **arguments: object) -> ToolCall:
    return ToolCall(f"c{number}", name, json.dumps(arguments, ensure_ascii=False))


def search(number: int, query: str) -> ToolCall:
    return call(number, "search_law", query=query)


ANSWER = "Người lao động được nghỉ hằng năm [Điều 113, khoản 1]."
MONEY = "Lương 10 triệu, làm 8 năm, trợ cấp thôi việc được bao nhiêu?"
LEAVE = call(9, "calc_leave", condition="binh_thuong", months_worked=132)

SCENARIOS: dict[str, tuple[str, dict[str, int], list[Reply]]] = {
    "many_rounds": (
        "Tôi được nghỉ phép năm mấy ngày?",
        {},
        [
            (search(1, "nghỉ hằng năm"), search(2, "nghỉ hằng năm"), LEAVE),
            (call(3, "get_article", article_no=113), call(4, "read_articles", article_ids=[113])),
            (search(5, "tiền lương ngày nghỉ"),),
            "xong",
            ANSWER,
        ],
    ),
    "trimmed": (
        "Công ty cho tôi nghỉ việc thì tôi được gì?",
        {"agent_max_planner_tokens": 12_000},
        [
            (search(1, "đơn phương chấm dứt"), search(2, "trợ cấp thôi việc")),
            (search(3, "bồi thường"),),
            (search(4, "thời hạn báo trước"),),
            "xong",
            ANSWER,
        ],
    ),
    "greeting": (
        "xin chào",
        {},
        [(call(1, "no_search_needed", reason="chào", reply="Chào bạn."),)],
    ),
    "calc_round": (
        MONEY,
        {},
        [
            (search(1, "trợ cấp thôi việc"), search(2, "tiền lương bình quân")),
            (search(3, "bảo hiểm thất nghiệp"), search(4, "thời gian làm việc")),
            "xong",
            (call(5, "calc_leave", condition="binh_thuong", months_worked=96),),
            ANSWER,
        ],
    ),
}


def _hashed(text: str) -> dict[str, str | int]:
    return {"sha256": hashlib.sha256(text.encode()).hexdigest()[:16], "len": len(text)}


def clipped(text: str) -> str | dict[str, str | int]:
    return _hashed(text) if len(text) > LONG else text


def short(value: object) -> object:
    if isinstance(value, str):
        return clipped(value)
    if isinstance(value, dict):
        return {key: short(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [short(item) for item in value]
    return value


def _messages(messages: Sequence[ChatMessage]) -> list[Message]:
    return [
        Message(
            role=m.role,
            content=clipped(m.content),
            tool_calls=[short([c.id, c.name, c.arguments]) for c in m.tool_calls],
            tool_call_id=m.tool_call_id,
        )
        for m in messages
    ]


def record_requests(llm: ScriptedLLM, sent: list[Sent]) -> None:
    """Write down every request the fake model gets."""
    choose, stream = llm.choose_tools, llm.stream

    async def choose_tools(
        messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]
    ) -> LLMResponse:
        declared: list[list[object]] = [
            [clipped(t.name), clipped(t.description), clipped(json.dumps(t.parameters))]
            for t in tools
        ]
        sent.append(Sent(choose=_messages(messages), tools=declared))
        return await choose(messages, tools)

    async def streamed(messages: Sequence[ChatMessage]) -> AsyncIterator[StreamPiece]:
        sent.append(Sent(stream=_messages(messages)))
        async for piece in stream(messages):
            yield piece

    setattr(llm, "choose_tools", choose_tools)  # noqa: B010 - mypy forbids assigning a method
    setattr(llm, "stream", streamed)  # noqa: B010


async def capture(name: str, flags: dict[str, object] | None = None) -> Recorded:
    question, limits, replies = SCENARIOS[name]
    settings = Settings(
        profile="shipping_v2",
        generator_provider="fake",
        embedder_provider="fake",
        vector_store="memory",
        auto_title=False,
    )
    settings = settings.model_copy(update={**limits, **(flags or {})})
    container = build_container(settings, persist_ledger=False)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    llm.queue(*replies)
    sent: list[Sent] = []
    record_requests(llm, sent)
    sink = RecordingEventSink()
    clock = FixedClock(datetime(2026, 12, 10, tzinfo=UTC))
    answer = await container.pipeline.run(question, RunEmitter(sink, clock, run_id=name))
    found = answer.search
    assert found is not None
    events = [e.model_dump(mode="json", exclude={"ts"}) for e in sink.events]
    recorded = Recorded(
        sent=sent,
        events=[{key: short(value) for key, value in event.items()} for event in events],
        stop_reason=found.stop_reason,
        planner_calls=found.planner_calls,
        tool_calls=[[c.name, clipped(c.argument), list(c.articles)] for c in found.tool_calls],
        articles=[a.article_no for a in answer.retrieved],
    )
    # Through JSON, so that it compares with what the fixture holds.
    loaded: Recorded = json.loads(json.dumps(recorded))
    return loaded


async def _all() -> dict[str, Recorded]:
    return {name: await capture(name) for name in SCENARIOS}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(_all()), ensure_ascii=False, indent=1, sort_keys=True))
