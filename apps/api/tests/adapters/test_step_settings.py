"""Per-step reasoning and output caps, and what the DeepSeek adapter reports of each call."""

import json
from collections.abc import Callable, Mapping
from typing import Literal

import httpx
import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.llm import ScriptedLLM
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM
from adapters.providers.http import ProviderHttp
from app.composition.llm_steps import build_step_models
from app.config import Settings
from ports.clock import Clock
from ports.llm_client import ChatMessage, StreamEnd, ToolSpec
from tests.adapters.test_deepseek_stream import ASK, NOW, PRICE, USAGE, meter

TOOL = ToolSpec("search_law", "", {})


def _llm(
    handler: Callable[[httpx.Request], httpx.Response],
    tool_step_reasoning: Literal["none", "low"] | None = None,
    answer_reasoning: Literal["none", "low"] | None = None,
) -> DeepSeekLLM:
    http = ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(handler)), backoff_s=0)
    chat = DeepSeekChat(
        http,
        meter(),
        FixedClock(NOW),
        base_url="http://ds",
        model_id="m",
        price=PRICE,
        max_output_tokens=9,
        tool_step_reasoning=tool_step_reasoning,
        answer_reasoning=answer_reasoning,
    )
    return DeepSeekLLM(chat)


def _reply(usage: Mapping[str, object]) -> dict[str, object]:
    return {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": usage}


def _stream_body(reasoning: str) -> str:
    chunks = [
        {"choices": [{"delta": {"reasoning_content": reasoning}}]},
        {"choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}]},
        {
            "choices": [],
            "usage": {**USAGE, "completion_tokens_details": {"reasoning_tokens": 7}},
        },
    ]
    return "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"


async def test_the_answer_and_the_tool_steps_each_send_their_own_effort() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        if body.get("stream"):
            return httpx.Response(200, text=_stream_body("nghĩ"))
        return httpx.Response(200, json=_reply(USAGE))

    llm = _llm(handler, tool_step_reasoning="none", answer_reasoning="low")
    await llm.choose_tools(ASK, [TOOL])
    [piece async for piece in llm.stream(ASK)]
    assert [body["reasoning_effort"] for body in sent] == ["none", "low"]


async def test_without_settings_no_effort_is_sent() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=_reply(USAGE))

    llm = _llm(handler)
    await llm.choose_tools(ASK, [TOOL])
    await llm.complete(ASK)
    assert all("reasoning_effort" not in body for body in sent)


async def test_reasoning_and_cached_tokens_are_reported() -> None:
    usage = {
        **USAGE,
        "prompt_cache_hit_tokens": 600,
        "prompt_cache_miss_tokens": 400,
        "completion_tokens_details": {"reasoning_tokens": 120},
    }
    llm = _llm(lambda _: httpx.Response(200, json=_reply(usage)))
    stats = (await llm.complete(ASK)).stats
    assert stats is not None
    assert (stats.cache_hit_tokens, stats.reasoning_tokens) == (600, 120)
    assert stats.first_token_ms is None


async def test_a_stream_reports_when_its_first_piece_of_reasoning_came() -> None:
    llm = _llm(lambda _: httpx.Response(200, text=_stream_body("nghĩ")))
    pieces = [piece async for piece in llm.stream([ChatMessage("user", "hỏi")])]
    end = pieces[-1]
    assert isinstance(end, StreamEnd) and end.stats is not None
    assert end.stats.first_token_ms is not None
    assert end.stats.reasoning_tokens == 7
    # The reasoning itself is never passed on.
    assert len(pieces) == 2


def _built(monkeypatch: pytest.MonkeyPatch, **flags: object) -> list[Settings]:
    built: list[Settings] = []

    def build(settings: Settings, _: object, __: Clock) -> ScriptedLLM:
        built.append(settings)
        return ScriptedLLM([])

    monkeypatch.setattr("app.composition.llm_steps.build_llm", build)
    base = ScriptedLLM([])
    settings = Settings().model_copy(update=flags)
    models = build_step_models(settings, base, meter(), FixedClock(NOW))
    steps = (models.planner_round1, models.planner_later, models.calc_fallback, models.answer)
    assert sum(model is not base for model in steps) == len(built)
    return built


def test_every_step_shares_one_model_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _built(monkeypatch) == []


def test_the_calc_round_can_have_no_reasoning_and_its_own_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    [calc] = _built(
        monkeypatch, reasoning_calc_fallback="none", calc_fallback_max_output_tokens=1000
    )
    assert (calc.tool_step_reasoning, calc.generator_max_output_tokens) == ("none", 1000)


@pytest.mark.parametrize("flag", ["reasoning_planner_round1", "reasoning_planner_later_rounds"])
def test_a_planner_step_can_be_set_alone(monkeypatch: pytest.MonkeyPatch, flag: str) -> None:
    [only] = _built(monkeypatch, **{flag: "low"})
    assert only.tool_step_reasoning == "low"
