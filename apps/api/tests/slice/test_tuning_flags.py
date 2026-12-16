"""The token and latency flags: off, the run is what `main` produced; on, only its own effect."""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from adapters.fakes.llm import Reply, ScriptedLLM
from app.agent_tuning_config import AgentTuningSettings
from app.config import PROFILES, Settings
from ports.errors import OutputTruncatedError
from ports.llm_client import ChatMessage, LLMResponse, ToolSpec
from tests.slice import tuning_scenarios as scenarios
from tests.slice.tuning_scenarios import (
    MONEY,
    SCENARIOS,
    Recorded,
    Sent,
    capture,
    search,
)

BASELINE: dict[str, Recorded] = json.loads(
    (Path(__file__).parent / "fixtures/tuning_baseline.json").read_text(encoding="utf-8")
)
CALC_NAMES = {"calc_severance", "calc_overtime", "calc_leave"}
ONE_PER_ROUND: list[Reply] = [
    (search(1, "một"),),
    (search(2, "hai"),),
    (search(3, "ba"),),
    (search(4, "bốn"),),
    "xong",
    "Không đủ căn cứ.",
]


async def run(name: str, **flags: object) -> Recorded:
    return await capture(name, flags)


def rounds(record: Recorded) -> list[Sent]:
    return [sent for sent in record["sent"] if "choose" in sent]


def shown(record: Recorded) -> list[dict[str, object]]:
    return [event for event in record["events"] if event["type"] != "run_delta"]


def offered(sent: Sent) -> list[object]:
    # A tool is kept as [name, description, parameters], each hashed when long.
    return [tool[0] for tool in sent["tools"]]


def tool_names(record: Recorded) -> list[object]:
    return [call[0] for call in record["tool_calls"]]


def test_every_flag_is_off_by_default_and_in_no_profile() -> None:
    settings = Settings(profile="shipping_v2")
    for name, field in AgentTuningSettings.model_fields.items():
        assert getattr(settings, name) == field.default, name
        assert all(name not in flags for flags in PROFILES.values()), name


@pytest.mark.parametrize("name", list(SCENARIOS))
async def test_with_every_flag_off_the_run_is_what_main_produced(name: str) -> None:
    assert await run(name) == BASELINE[name]


@pytest.mark.parametrize("name", list(SCENARIOS))
async def test_parallel_tools_changes_nothing_that_is_sent_or_shown(name: str) -> None:
    assert await run(name, parallel_tools=True) == BASELINE[name]


async def test_dedupe_shortens_what_is_sent_again_and_nothing_else() -> None:
    record, before = await run("many_rounds", dedupe_resent_articles=True), BASELINE["many_rounds"]

    def tool_chars(found: Recorded) -> int:
        contents = [m["content"] for m in rounds(found)[-1]["choose"] if m["role"] == "tool"]
        return sum(int(c["len"]) if isinstance(c, dict) else len(c) for c in contents)

    # The two searches of the first round used the same query.
    assert tool_chars(record) < tool_chars(before)
    assert rounds(record)[0] == rounds(before)[0]
    assert record["articles"] == before["articles"]
    assert record["tool_calls"] == before["tool_calls"]
    assert record["stop_reason"] == before["stop_reason"]
    assert record["planner_calls"] == before["planner_calls"]
    # The events differ only in the usage reported at the end: fewer input tokens.
    assert shown(record) == shown(before)


async def test_calc_schema_is_left_out_of_a_question_without_a_calculation() -> None:
    record = await run("many_rounds", calc_schema_on_demand=True)
    assert all(CALC_NAMES.isdisjoint(offered(sent)) for sent in rounds(record))


async def test_calc_schema_stays_when_figures_and_an_amount_are_asked() -> None:
    assert await run("calc_round", calc_schema_on_demand=True) == BASELINE["calc_round"]


async def test_a_stable_tool_list_keeps_no_search_after_the_first_round() -> None:
    record = await run("many_rounds", stable_tool_list=True)
    listed = [offered(sent) for sent in rounds(record)]
    assert all(names == listed[0] for names in listed)
    assert listed[0][-1] == "no_search_needed"
    assert record["events"] == BASELINE["many_rounds"]["events"]


async def test_no_search_asked_in_a_later_round_only_ends_the_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = scenarios.call(2, "no_search_needed", reason="đủ", reply="Không hiện.")
    replies: list[Reply] = [(search(1, "nghỉ phép"),), (done,), "Không đủ căn cứ."]
    monkeypatch.setitem(SCENARIOS, "late_skip", ("Nghỉ phép?", {}, replies))
    record = await run("late_skip", stable_tool_list=True)
    assert record["planner_calls"] == 2
    assert tool_names(record) == ["search_law"]
    assert record["stop_reason"] == "enough"


@pytest.mark.parametrize(
    ("flags", "searches"),
    [
        ({"planner_round_cap_3": True}, 3),
        ({"planner_round_cap_2": True}, 2),
        ({"planner_round_cap_2": True, "planner_round_cap_3": True}, 2),
    ],
)
async def test_the_round_cap_ends_the_search_without_another_planner_call(
    monkeypatch: pytest.MonkeyPatch, flags: dict[str, object], searches: int
) -> None:
    replies = [*ONE_PER_ROUND[:searches], ONE_PER_ROUND[-1]]
    monkeypatch.setitem(SCENARIOS, "capped", ("Nghỉ phép?", {}, replies))
    record = await run("capped", **flags)
    assert record["planner_calls"] == searches
    assert len(record["tool_calls"]) == searches
    assert record["stop_reason"] == "round_cap"


async def test_a_round_cap_keeps_the_round_reserved_for_the_calculators(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    leave = scenarios.call(3, "calc_leave", condition="binh_thuong", months_worked=96)
    replies: list[Reply] = [(search(1, "a"),), (search(2, "b"),), (leave,), "Không đủ căn cứ."]
    monkeypatch.setitem(SCENARIOS, "capped_calc", (MONEY, {}, replies))
    record = await run("capped_calc", planner_round_cap_2=True)
    assert tool_names(record)[-1] == "calc_leave"


def _cut_the_calc_round(monkeypatch: pytest.MonkeyPatch) -> None:
    original = scenarios.record_requests

    def record(llm: ScriptedLLM, sent: list[Sent]) -> None:
        original(llm, sent)
        choose = llm.choose_tools

        async def cut(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> LLMResponse:
            reply: LLMResponse = await choose(messages, tools)
            # The calculators' own round offers nothing else; its reply is used up, then lost.
            if {tool.name for tool in tools} == CALC_NAMES:
                raise OutputTruncatedError("cut at the output limit")
            return reply

        setattr(llm, "choose_tools", cut)  # noqa: B010 - mypy forbids assigning a method

    monkeypatch.setattr(scenarios, "record_requests", record)


@pytest.mark.parametrize(
    ("flags", "stop_reason"),
    [({}, "planner_error"), ({"calc_fallback_max_output_tokens": 1000}, "tool_limit")],
)
async def test_a_cut_calc_round_is_an_error_only_without_its_own_cap(
    monkeypatch: pytest.MonkeyPatch, flags: dict[str, object], stop_reason: str
) -> None:
    _cut_the_calc_round(monkeypatch)
    # A step with its own settings gets its own model; the script is in the shared one.
    monkeypatch.setattr("app.composition.llm_steps._tool_step", lambda _, base, *args: base)
    record = await run("calc_round", **flags)
    assert record["stop_reason"] == stop_reason
