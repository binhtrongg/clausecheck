"""The plan_once measurement: arm flags, turns, the gate and the section-6 criteria. No provider."""

from datetime import datetime, timedelta, timezone

import pytest
from eval.runners.planner_arch_ab import _alternate, _peak
from eval.runners.planner_arch_arms import ARMS, Arm, arm_settings, trio_order
from eval.runners.planner_arch_gate import MAX_COVERAGE_DROP, coverage, gate_stops
from eval.runners.planner_arch_report import ArmMetrics, criteria

from app.config import Settings

VIETNAM = timezone(timedelta(hours=7))


def _metrics(name: str, p50: float, p95: float, cost: float) -> ArmMetrics:
    return ArmMetrics(
        name=name,
        answers=44,
        ttft_p50=p50,
        ttft_p95=p95,
        planner_calls_max=2,
        cost_per_1000_usd=cost,
        coverage=0.8,
    )


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_gives_both_planner_flags_explicitly(arm: Arm) -> None:
    settings = arm_settings(Settings(profile="shipping_v2"), arm)
    expected_plan_once = arm in ("C1", "C2")
    assert (settings.planner_architecture == "plan_once") is expected_plan_once
    assert settings.planner_round_cap_2 is (arm == "R")


def test_the_trio_gives_each_arm_a_turn_at_going_first() -> None:
    first = {trio_order(index)[0] for index in range(3)}
    assert first == {"A", "C1", "C2"}


def test_coverage_counts_only_the_required_articles() -> None:
    assert coverage([37, 137], [37]) == 0.5
    assert coverage([37, 137], [37, 137, 48]) == 1.0
    assert coverage([], [1]) is None


def test_the_gate_stops_only_when_coverage_drops_past_the_limit() -> None:
    assert not gate_stops(0.80, 0.80 - MAX_COVERAGE_DROP + 0.01)
    assert gate_stops(0.80, 0.70)


def test_the_gate_stops_when_either_coverage_is_missing() -> None:
    assert gate_stops(None, 0.5)


def test_a_clear_gain_passes_every_decidable_criterion() -> None:
    a = _metrics("A", 12.0, 18.0, 3.5)
    c1 = _metrics("C1", 9.5, 18.3, 3.6)
    c2 = _metrics("C2", 9.8, 18.1, 3.6)
    results = criteria(a, c1, c2, gain=2.5, c_calls=[1, 2, 2])
    decided = {name: ok for name, ok, _ in results if ok is not None}
    assert decided and all(decided.values())
    assert [name for name, ok, _ in results if ok is None] == ["3 hành vi và điểm mềm (judge)"]


def test_a_p50_gain_under_two_seconds_fails_the_p50_criterion() -> None:
    a = _metrics("A", 12.0, 18.0, 3.5)
    c1 = _metrics("C1", 11.5, 18.0, 3.5)
    c2 = _metrics("C2", 9.8, 18.0, 3.5)
    results = criteria(a, c1, c2, gain=2.5, c_calls=[1])
    assert results[0][1] is False


def test_a_third_planner_call_fails_the_call_limit() -> None:
    a = _metrics("A", 12.0, 18.0, 3.5)
    results = criteria(a, a, a, gain=None, c_calls=[1, 3])
    assert results[4][1] is False


def test_the_peak_check_reads_vietnam_time_as_double_price_from_eight() -> None:
    settings = Settings()
    assert not _peak(settings, datetime(2026, 12, 17, 7, 59, tzinfo=VIETNAM))
    assert _peak(settings, datetime(2026, 12, 17, 8, 0, tzinfo=VIETNAM))
    assert not _peak(settings, datetime(2026, 12, 17, 11, 0, tzinfo=VIETNAM))


def test_two_arms_swap_their_order_from_one_question_to_the_next() -> None:
    assert _alternate(("C1", "C2"), 0) == ("C1", "C2")
    assert _alternate(("C1", "C2"), 1) == ("C2", "C1")
    assert _alternate(("C1", "C2"), 2) == ("C1", "C2")
