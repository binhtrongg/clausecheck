"""The per-request spending cap holds inside the search graph (fake provider transport)."""

import asyncio
import dataclasses
from datetime import UTC, datetime

import httpx
from pydantic import TypeAdapter

from adapters.fakes.clock import FixedClock
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from agent.agentic import AgenticSearch
from agent.answer import AnswerPipeline
from agent.graph import SearchLimits
from agent.tools import SearchLawTool
from app.chat import stream_run
from app.composition import Container, build_container
from app.config import Settings
from events.schema import BlockStart, BlockStop, ErrorEvent, Event, StepBlock
from tests.slice.support import build_pipeline

CLOCK = FixedClock(datetime(2026, 12, 8, 20, tzinfo=UTC))


class _Provider:
    """Always asks for one more search; each call costs more than the whole run cap."""

    def __init__(self) -> None:
        self.requests = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        function = {"name": "search_law", "arguments": '{"query": "thử việc"}'}
        call = {"id": f"c{self.requests}", "type": "function", "function": function}
        choice = {"message": {"tool_calls": [call]}, "finish_reason": "tool_calls"}
        usage = {"prompt_tokens": 1_000_000, "completion_tokens": 0}
        return httpx.Response(200, json={"choices": [choice], "usage": usage})


async def _container(provider: _Provider) -> Container:
    meter = UsageMeter(CLOCK, Caps(0.5, None, 10_000), None)
    client = httpx.AsyncClient(transport=httpx.MockTransport(provider))
    llm = DeepSeekLLM(
        DeepSeekChat(
            ProviderHttp(client, backoff_s=0),
            meter,
            CLOCK,
            base_url="http://ds",
            model_id="m",
            price=TokenPrice(input=1.0, output=1.0),
            max_output_tokens=9,
        )
    )
    retriever = (await build_pipeline([])).retriever
    agent = AgenticSearch(
        llm,
        {"search_law": SearchLawTool(retriever, top_k=1)},
        retriever,
        fallback_top_k=2,
        limits=SearchLimits(),
    )
    pipeline = AnswerPipeline(retriever, llm, top_k=2, agent=agent)
    return dataclasses.replace(build_container(Settings()), pipeline=pipeline, meter=meter)


async def _events(container: Container) -> list[Event]:
    adapter: TypeAdapter[Event] = TypeAdapter(Event)
    return [adapter.validate_json(str(sse.data)) async for sse in stream_run(container, "hỏi")]


def _assert_stopped_for_budget(events: list[Event]) -> None:
    last = events[-1]
    assert isinstance(last, ErrorEvent)
    assert (last.code, last.retryable) == ("budget_exceeded", False)
    started = [e for e in events if isinstance(e, BlockStart)]
    assert len(started) == len([e for e in events if isinstance(e, BlockStop)])
    kinds = [e.block.kind for e in started if isinstance(e.block, StepBlock)]
    # One search from the graph and no fallback search after the cap stopped it.
    assert kinds[:2] == ["plan", "search_law"]
    assert kinds.count("search_law") == 1


async def test_cap_reached_mid_graph_ends_the_run_without_retry() -> None:
    provider = _Provider()
    _assert_stopped_for_budget(await _events(await _container(provider)))
    assert provider.requests == 1


async def test_each_request_has_its_own_count_inside_the_graph() -> None:
    provider = _Provider()
    container = await _container(provider)
    for events in await asyncio.gather(_events(container), _events(container)):
        _assert_stopped_for_budget(events)
    _assert_stopped_for_budget(await _events(container))
    assert provider.requests == 3
