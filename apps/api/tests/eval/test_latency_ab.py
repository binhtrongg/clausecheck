"""The logging of a measured run, and the comparison of its arms, with fake adapters."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from eval.runners import latency_ab
from eval.runners.dataset import DevQuestion
from eval.runners.latency_ab_metrics import Arm
from eval.runners.latency_ab_report import criteria, render
from eval.runners.oracle_score import Scored
from eval.runners.report import (
    AnswerRecord,
    CallTrace,
    QuestionResult,
    Report,
    RunConfig,
    Usage,
)
from eval.runners.shipping_run import one_question
from eval.runners.tracing import traced

from adapters.fakes.llm import ScriptedLLM
from app.composition import build_container
from app.config import Settings
from ingestion.index.law_index import index_law
from tests.slice.tuning_scenarios import SCENARIOS

QUESTION = DevQuestion(
    id="q900",
    group="A",
    question=SCENARIOS["many_rounds"][0],
    has_attachment=False,
    attachments=[],
    expected=[113],
    label_verified=False,
    core=[113],
    roles_reviewed=False,
)


async def _measured() -> QuestionResult:
    settings = Settings(
        profile="shipping_v2",
        generator_provider="fake",
        embedder_provider="fake",
        vector_store="memory",
        auto_title=False,
    )
    container = build_container(settings, persist_ledger=False)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    assert isinstance(container.llm, ScriptedLLM)
    container.llm.queue(*SCENARIOS["many_rounds"][2])
    return await one_question(container, traced(container, settings), QUESTION)


async def test_every_call_of_a_measured_question_is_recorded() -> None:
    answer = (await _measured()).answer
    assert answer is not None and answer.timings is not None
    assert [(c.step, c.round) for c in answer.calls] == [
        ("planner_round1", 1),
        ("planner_later", 2),
        ("planner_later", 3),
        ("planner_later", 4),
        ("answer", None),
    ]
    assert answer.calls[-1].first_text_ms is not None
    kinds = [t.kind for t in answer.tool_traces]
    assert {"embed", "qdrant", "step:search_law", "step:get_article"} <= set(kinds)
    assert len(answer.timings.rounds) == 4
    # One line for each planning call that was sent results.
    assert len(answer.repeats) == 3
    assert answer.repeats[0].same_round_articles > 0
    assert answer.repeats[0].earlier_rounds_articles == 0


async def test_the_record_keeps_no_text_of_the_question_or_the_law() -> None:
    answer = (await _measured()).answer
    assert answer is not None
    kept = json.dumps(
        [item.model_dump() for item in (*answer.calls, *answer.tool_traces, *answer.repeats)]
    )
    assert "nghỉ" not in kept


def test_the_two_arms_set_every_flag_and_differ_only_in_the_bundle() -> None:
    assert set(latency_ab.BASELINE) == set(latency_ab.BUNDLE) <= set(Settings.model_fields)
    changed = {k for k, v in latency_ab.BUNDLE.items() if latency_ab.BASELINE[k] != v}
    assert changed == {
        "dedupe_resent_articles",
        "parallel_tools",
        "calc_schema_on_demand",
        "stable_tool_list",
        "planner_round_cap_3",
        "reasoning_calc_fallback",
        "calc_fallback_max_output_tokens",
    }


def test_the_estimate_refuses_to_run_without_the_session_ledger(tmp_path: Path) -> None:
    report = tmp_path / "r.json"
    report.write_text(_report([_record(1.0, 100, 0.004)]).model_dump_json(), encoding="utf-8")
    with pytest.raises(SystemExit):
        latency_ab.estimate(report, tmp_path / "missing.json", 33)
    ledger = tmp_path / "usage.json"
    ledger.write_text('{"session_usd": 2.5}', encoding="utf-8")
    found = latency_ab.estimate(report, ledger, 33)
    assert found.generation_usd == pytest.approx(0.012)
    assert found.session_spent_usd == 2.5


def _record(seconds: float, tokens_in: int, cost: float) -> QuestionResult:
    answer = AnswerRecord(
        id="q900",
        text="",
        citations=["Điều 113 khoản 1"],
        ungrounded=[],
        rejected_text=None,
        llm_calls=1,
        input_tokens=tokens_in,
        output_tokens=1,
        attachment_ignored=False,
        context=[113],
        first_text_seconds=seconds,
        cost_usd=cost,
        arm_position=1,
        calls=[CallTrace(step="answer", start_ms=0, duration_ms=1, input_tokens=tokens_in)],
    )
    return QuestionResult(
        id="q900", group="A", expected=[113], ranked=[], label_verified=False, answer=answer
    )


def _report(results: list[QuestionResult]) -> Report:
    config = RunConfig(
        embedder_provider="fake",
        embedder_id="e",
        embedder_dim=8,
        generator_provider="fake",
        generator_model="m",
        reranker="none",
        vector_store="memory",
        top_k=5,
        chunking="c",
        prompt_version="p",
        git_commit="abc",
    )
    usage = Usage(
        estimated_usd=0,
        cost_usd=0,
        session_usd=0,
        requests=0,
        input_tokens=0,
        output_tokens=0,
        neurons=0,
        neurons_today=0,
    )
    return Report(
        started_at=datetime(2026, 12, 16, tzinfo=UTC),
        config=config,
        usage=usage,
        stopped_early=None,
        summary=[],
        misses=[],
        results=results,
    )


def _arm(name: str, seconds: float, tokens_in: int, *, violations: int = 0) -> Arm:
    scored = Scored(1.0, True, False, violations, True)
    return Arm(name, _report([_record(seconds, tokens_in, tokens_in / 1e6)]), {"q900": scored}, {})


def test_a_gain_smaller_than_the_noise_between_baselines_is_not_a_conclusion() -> None:
    rows = "\n".join(criteria(_arm("A1", 10, 100), _arm("A2", 14, 100), _arm("B", 11, 50)))
    assert "TTFT p50 giảm | chưa kết luận" in rows
    assert "Input token/câu giảm | đạt" in rows


def test_a_violation_neither_baseline_had_fails_the_criterion() -> None:
    bundle = _arm("B", 1, 50, violations=1)
    rows = "\n".join(criteria(_arm("A1", 10, 100), _arm("A2", 10, 100), bundle))
    assert "Không câu nào có vi phạm mới | KHÔNG đạt: q900" in rows


def test_quality_is_held_to_the_judged_baseline_alone() -> None:
    unjudged = Arm("A2", _report([_record(10, 100, 1e-4)]), {}, {})
    arms = [_arm("A1", 10, 100), unjudged, _arm("B", 5, 50)]
    rows = "\n".join(criteria(*arms))
    assert "behavior_ok không giảm | đạt" in rows
    assert "Điểm mềm >= A1 - 0.03 | đạt" in rows
    assert "| behavior_ok | 1/1 | - | 1/1 |" in render(arms)


def test_the_page_has_every_section() -> None:
    page = render([_arm("A1", 10, 100), _arm("A2", 11, 100), _arm("B", 5, 50)])
    for title in (
        "Tiêu chí",
        "Tổng",
        "Từng câu",
        "Nhóm nhiều vấn đề",
        "Thời gian",
        "Bài gửi trùng",
        "Cache",
    ):
        assert f"## {title}" in page
