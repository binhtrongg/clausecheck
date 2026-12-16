"""The plan_once flag: one planning round, a second only by the rule in agent/plan_once.py."""

import pytest

from adapters.fakes.llm import Reply
from agent.plan_once import (
    PLAN_ONCE_ROUNDS,
    SEARCHES_FOR_SECOND_ROUND,
    FirstRound,
    needs_second_round,
)
from app.agent_tuning_config import AgentTuningSettings
from app.composition.ai import _check_agent_flags
from app.config import Settings
from tests.slice.tuning_scenarios import ANSWER, MONEY, SCENARIOS, capture, search

ONE_ROUND_QUESTION = "Tôi được nghỉ phép năm mấy ngày?"
PLAN_ONCE: dict[str, object] = {"planner_architecture": "plan_once"}


def test_one_round_with_articles_needs_no_second_round() -> None:
    assert not needs_second_round(FirstRound(searches=1, articles=4, attachment=False))
    assert not needs_second_round(FirstRound(searches=2, articles=1, attachment=False))


def test_an_attachment_always_asks_for_a_second_round() -> None:
    assert needs_second_round(FirstRound(searches=1, articles=4, attachment=True))


def test_several_searches_in_the_first_round_ask_for_a_second() -> None:
    many = FirstRound(searches=SEARCHES_FOR_SECOND_ROUND, articles=9, attachment=False)
    assert needs_second_round(many)
    assert not needs_second_round(
        FirstRound(searches=SEARCHES_FOR_SECOND_ROUND - 1, articles=9, attachment=False)
    )


def test_searches_that_found_nothing_ask_for_a_second_round() -> None:
    assert needs_second_round(FirstRound(searches=1, articles=0, attachment=False))
    assert needs_second_round(FirstRound(searches=2, articles=0, attachment=False))


def test_no_search_in_the_first_round_does_not_ask_for_a_second() -> None:
    assert not needs_second_round(FirstRound(searches=0, articles=0, attachment=False))


def test_plan_once_never_goes_past_two_planning_rounds() -> None:
    assert PLAN_ONCE_ROUNDS == 2
    settings = AgentTuningSettings(planner_architecture="plan_once")
    assert settings.max_planner_rounds == 2


def test_every_plan_once_default_is_off() -> None:
    assert AgentTuningSettings().planner_architecture == "default"


def test_plan_once_is_refused_with_the_planner() -> None:
    settings = Settings(profile="shipping").model_copy(
        update={"planner": True, "planner_architecture": "plan_once"}
    )
    with pytest.raises(ValueError, match="planner_architecture"):
        _check_agent_flags(settings)


def test_plan_once_is_accepted_on_the_agentic_loop() -> None:
    settings = Settings(profile="shipping").model_copy(
        update={"planner": False, "agentic": True, "planner_architecture": "plan_once"}
    )
    _check_agent_flags(settings)


async def test_a_round_with_articles_is_the_only_planning_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies: list[Reply] = [(search(1, "nghỉ hằng năm"),), ANSWER]
    monkeypatch.setitem(SCENARIOS, "po_one", (ONE_ROUND_QUESTION, {}, replies))
    record = await capture("po_one", PLAN_ONCE)
    assert record["planner_calls"] == 1
    assert record["stop_reason"] == "enough"


async def test_three_searches_in_the_first_round_plan_a_second_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = (search(1, "nghỉ hằng năm"), search(2, "phép năm"), search(3, "ngày nghỉ"))
    replies: list[Reply] = [first, "xong", ANSWER]
    monkeypatch.setitem(SCENARIOS, "po_three", (ONE_ROUND_QUESTION, {}, replies))
    record = await capture("po_three", PLAN_ONCE)
    assert record["planner_calls"] == 2


async def test_a_planner_that_keeps_asking_gets_at_most_two_rounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = (search(1, "nghỉ hằng năm"), search(2, "phép năm"), search(3, "ngày nghỉ"))
    replies: list[Reply] = [
        first,
        (search(4, "tiền lương ngày nghỉ"),),
        ANSWER,
    ]
    monkeypatch.setitem(SCENARIOS, "po_keeps", (ONE_ROUND_QUESTION, {}, replies))
    record = await capture("po_keeps", PLAN_ONCE)
    assert record["planner_calls"] <= 2


async def test_the_calculator_round_never_adds_a_third_planning_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Two planning rounds are the whole budget with plan_once; the calculators' fallback round
    # is a planning call too, so it must not run after a second round.
    first = (search(1, "nghỉ hằng năm"), search(2, "phép năm"), search(3, "ngày nghỉ"))
    replies: list[Reply] = [first, (search(4, "tiền lương ngày nghỉ"),), ANSWER]
    monkeypatch.setitem(SCENARIOS, "po_calc_cap", (MONEY, {}, replies))
    record = await capture("po_calc_cap", {**PLAN_ONCE, "reserve_calc_round": True})
    assert record["planner_calls"] == 2
    assert "calc_leave" not in [name for name, _, _ in record["tool_calls"]]
