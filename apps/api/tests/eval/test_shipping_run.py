"""The shipping run estimates first, stays under the hard cap, and keeps what it answered."""

import json
from pathlib import Path

import pytest
from eval.runners.shipping_estimate import (
    DECISION_LOG_USD_PER_ANSWER,
    HARD_CAP_USD,
    JUDGE_USD_PER_CASE,
    average_cost,
    describe,
    estimate,
    session_spent,
)
from eval.runners.shipping_run import dev_questions, shipping_settings

from app.config import Settings


def write_report(folder: Path, name: str, costs: list[float | None]) -> None:
    results = [{"answer": {"cost_usd": c}} for c in costs] + [{"answer": None}]
    (folder / name).write_text(json.dumps({"results": results}), encoding="utf-8")


def test_the_average_comes_from_saved_plan_v0_reports(tmp_path: Path) -> None:
    write_report(tmp_path, "dev-agentic-plan-v0-run1-x.json", [0.002, 0.004, None])
    write_report(tmp_path, "dev-agentic-plan-v1-run1-x.json", [9.0])  # another prompt: ignored
    per_answer, source = average_cost(tmp_path)
    assert per_answer == pytest.approx(0.003) and "2 saved plan-v0" in source


def test_without_reports_the_figure_of_the_decision_log_is_used_and_said_so(tmp_path: Path) -> None:
    per_answer, source = average_cost(tmp_path)
    assert per_answer == DECISION_LOG_USD_PER_ANSWER and "decision-log" in source


def test_the_estimate_is_questions_times_the_average_and_checked_against_both_caps(
    tmp_path: Path,
) -> None:
    ledger = tmp_path / "usage.json"
    ledger.write_text('{"session_usd": 1.5563}', encoding="utf-8")
    found = estimate(26, tmp_path, ledger, session_cap_usd=1.5)
    assert found.answers_usd == pytest.approx(26 * DECISION_LOG_USD_PER_ANSWER)
    assert found.total_usd == pytest.approx(found.answers_usd + 26 * JUDGE_USD_PER_CASE)
    assert found.within_cap and found.session_blocks
    assert "raise it first" in describe(found)
    assert not estimate(26, tmp_path, ledger, session_cap_usd=1.8).session_blocks


def test_a_run_cannot_be_given_more_than_the_hard_cap(tmp_path: Path) -> None:
    assert estimate(10, tmp_path, None, None, cap_usd=5.0).cap_usd == HARD_CAP_USD
    assert estimate(10, tmp_path, None, None, cap_usd=0.1).cap_usd == 0.1
    assert not estimate(1000, tmp_path, None, None).within_cap
    assert session_spent(tmp_path / "missing.json") == 0.0


def test_the_questions_are_the_dev_ones_and_a_group_can_be_left_out() -> None:
    everything = dev_questions(set())
    without_e = dev_questions({"E"})
    assert len(everything) == 28 and len(without_e) < len(everything)
    assert all(q.group != "E" for q in without_e)


def test_fake_adapters_are_refused_so_that_nothing_fake_is_measured() -> None:
    with pytest.raises(SystemExit, match="fake"):
        shipping_settings()
    assert Settings(profile="shipping").agentic  # the profile itself is what the run uses


def test_a_measurement_never_makes_the_conversation_naming_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLAUSECHECK_GENERATOR_PROVIDER", "deepseek")
    monkeypatch.setenv("CLAUSECHECK_EMBEDDER_PROVIDER", "cloudflare")
    assert Settings(profile="shipping").auto_title is True
    assert shipping_settings().auto_title is False
