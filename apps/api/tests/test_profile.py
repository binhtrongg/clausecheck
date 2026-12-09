"""The `shipping` profile: one name for the delivered flags, and the calculators on that path."""

from datetime import UTC, datetime

import pytest

from adapters.fakes.clock import FixedClock
from adapters.fakes.event_sink import RecordingEventSink
from adapters.fakes.llm import ScriptedLLM
from agent.agentic import AgenticSearch
from agent.amendments import PendingAmendments
from app.composition import build_container
from app.config import PROFILES, Settings
from events.emitter import RunEmitter
from events.schema import BlockStart, StepBlock
from ports.llm_client import ToolCall

SEVERANCE = '{"kind": "thoi_viec", "months_worked": 12, "average_salary_vnd": 10000000}'


def test_the_shipping_profile_turns_on_what_is_delivered_and_leaves_the_rest_off() -> None:
    settings = Settings(profile="shipping")
    assert (settings.agentic, settings.calc_tools, settings.pending_amendments) == (True,) * 3
    assert (settings.input_guard, settings.pii_masking, settings.streaming) == (True,) * 3
    assert (settings.planner, settings.planner_supplement) == (False, False)
    assert (settings.reranker_provider, settings.retrieval_mode) == ("none", "dense")
    assert settings.rewrite_mode == "off"
    assert settings.auto_title is True


def test_choosing_no_profile_changes_no_default() -> None:
    plain = Settings(profile="default")
    assert Settings().model_dump() == plain.model_dump()
    assert (plain.agentic, plain.calc_tools, plain.pending_amendments) == (False,) * 3
    assert plain.planner is False
    assert plain.auto_title is False


def test_the_profile_can_be_chosen_with_one_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUSECHECK_PROFILE", "shipping")
    settings = Settings()
    assert settings.profile == "shipping" and settings.agentic and settings.calc_tools


def test_a_value_given_on_its_own_beats_the_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(profile="shipping", pii_masking=False).pii_masking is False
    monkeypatch.setenv("CLAUSECHECK_PROFILE", "shipping")
    monkeypatch.setenv("CLAUSECHECK_AGENTIC", "false")
    assert Settings().agentic is False


def test_every_name_in_a_profile_is_a_setting() -> None:
    for values in PROFILES.values():
        assert set(values) <= set(Settings.model_fields)


async def test_the_shipping_pipeline_runs_a_calculator_and_cites_the_article_it_rests_on() -> None:
    container = build_container(Settings(profile="shipping"), persist_ledger=False)
    agent = container.pipeline.agent
    assert isinstance(agent, AgenticSearch)
    assert isinstance(container.pipeline.amendments, PendingAmendments)
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    # The planner calls the severance calculator, says it is done, then the answer is written.
    llm.queue(
        (ToolCall("c1", "calc_severance", SEVERANCE),),
        "xong",
        "Bạn được trợ cấp 5.000.000 đồng [Điều 46].",
    )
    sink = RecordingEventSink()
    clock = FixedClock(datetime(2026, 12, 9, tzinfo=UTC))
    answer = await container.pipeline.run(
        "Tôi làm 12 tháng, lương 10 triệu, nghỉ việc thì được trợ cấp bao nhiêu?",
        RunEmitter(sink, clock, "r1"),
    )
    assert [c.article_no for c in answer.citations] == [46]
    assert answer.streamed is True
    assert answer.search is not None and len(answer.search.calculations) == 1
    assert "5.000.000 đồng" in llm.requests[-1][-1].content
    kinds = [
        e.block.kind
        for e in sink.events
        if isinstance(e, BlockStart) and isinstance(e.block, StepBlock)
    ]
    assert "calc" in kinds


async def test_the_start_of_every_prompt_is_the_same_so_a_provider_can_cache_it() -> None:
    container = build_container(Settings(profile="shipping"), persist_ledger=False)
    llm = container.llm
    assert isinstance(llm, ScriptedLLM)
    # Two different questions, each: the planner says it is done, then the answer is written.
    llm.queue("xong", "Theo [Điều 2].", "xong", "Theo [Điều 2].")
    clock = FixedClock(datetime(2026, 12, 9, tzinfo=UTC))
    for question in ("Câu hỏi của Nguyễn Văn A?", "Câu khác của Trần Thị B, 12 tháng?"):
        await container.pipeline.run(question, RunEmitter(RecordingEventSink(), clock, "r"))
    first_plan, first_answer, second_plan, second_answer = llm.requests
    assert first_plan[0] == second_plan[0] and first_answer[0] == second_answer[0]
    assert first_plan[0] != first_answer[0]
    # What varies is only in the last message.
    assert first_plan[-1] != second_plan[-1] and first_answer[-1] != second_answer[-1]
