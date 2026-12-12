"""`user_article_hint`: one more paragraph for the planner, and nothing else changes."""

import re
from collections.abc import Sequence

import pytest
from eval.runners.article_hint_trial import QUESTIONS, trial

from adapters.fakes.event_sink import RecordingEventSink
from agent.persona import ARTICLE_HINT_ADDENDUM
from app.composition import build_container
from app.config import PROFILES, Profile, Settings
from ports.llm_client import ChatMessage, ToolCall, ToolSpec
from tests.slice.test_xref_agent import container_for, emitter

QUESTION = "Điều 46 quy định gì?"
Turn = tuple[list[list[ChatMessage]], list[list[ToolSpec]], list[str]]


async def _turn(profile: Profile, *, hint: bool | None) -> Turn:
    """What the model is sent, the tools it is offered and the events of one turn."""
    # None leaves the flag as the profile has it.
    overrides = {} if hint is None else {"user_article_hint": hint}
    container, llm = await container_for(profile, **overrides)
    offered: list[list[ToolSpec]] = []
    choose = llm.choose_tools

    async def spy(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> object:
        offered.append(list(tools))
        return await choose(messages, tools)

    llm.choose_tools = spy  # type: ignore[assignment,method-assign]  # records and passes on
    llm.queue((ToolCall("c1", "get_article", '{"article_no": 46}'),), "xong", "Theo [Điều 46].")
    sink = RecordingEventSink()
    await container.pipeline.run(QUESTION, emitter(sink))
    # The longer prompt is counted, so the input tokens alone may differ between the two.
    events = [re.sub(r'"input_tokens":\d+', "", e.model_dump_json()) for e in sink.events]
    return [list(request) for request in llm.requests], offered, events


def test_only_shipping_v2_turns_the_hint_on() -> None:
    assert [p for p, flags in PROFILES.items() if "user_article_hint" in flags] == ["shipping_v2"]
    assert {p: Settings(profile=p).user_article_hint for p in PROFILES} == {
        "default": False,
        "shipping": False,
        "shipping_v2": True,
    }


async def test_shipping_v2_as_it_comes_is_the_flag_on_and_shipping_is_the_flag_off() -> None:
    assert await _turn("shipping_v2", hint=None) == await _turn("shipping_v2", hint=True)
    assert await _turn("shipping", hint=None) == await _turn("shipping", hint=False)


@pytest.mark.parametrize("profile", ["shipping", "shipping_v2"])
async def test_the_addendum_is_the_only_difference(profile: Profile) -> None:
    off_requests, off_tools, off_events = await _turn(profile, hint=False)
    on_requests, on_tools, on_events = await _turn(profile, hint=True)
    assert (on_tools, on_events) == (off_tools, off_events)
    assert all(ARTICLE_HINT_ADDENDUM not in m.content for r in off_requests for m in r)
    # The planner's calls get the paragraph at the end of its prompt; the answer call does not.
    *planning, answer = on_requests
    *planning_off, answer_off = off_requests
    for sent, before in zip(planning, planning_off, strict=True):
        assert sent[0].content == f"{before[0].content}\n\n{ARTICLE_HINT_ADDENDUM}"
        assert sent[1:] == before[1:]
    assert answer == answer_off


def test_the_hint_needs_the_tool_loop() -> None:
    with pytest.raises(ValueError, match="user_article_hint"):
        build_container(Settings(user_article_hint=True), persist_ledger=False)


async def test_the_trial_reports_the_tool_calls_of_each_question() -> None:
    container, llm = await container_for("shipping_v2")
    llm.queue(
        (ToolCall("c1", "get_article", '{"article_no": 46}'),), "xong", "xong", "xong", "xong"
    )
    lines = await trial(container, Settings(profile="shipping_v2", user_article_hint=True))
    assert len(lines) == len(QUESTIONS)
    assert "get_article(46)" in lines[0] and "no tool call" in lines[1]
