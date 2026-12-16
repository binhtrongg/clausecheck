"""Criteria of section 6 of eval/reports/dev-planner-arch-step1.md, computed from saved reports.

TTFT is `first_text_seconds`: from the start of the run to the first text the user would see.
Criterion 3 (behaviour and score) needs the judge; it is added from the graded reports.
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from eval.runners.latency_ab_metrics import mean, quantile
from eval.runners.planner_arch_gate import coverage
from eval.runners.report import AnswerRecord, QuestionResult, Report

MAX_P95_EXCESS_S = 0.6
MIN_P50_GAIN_S = 2.0
MAX_COST_RATIO = 1.1
MAX_PLANNER_CALLS = 2


@dataclass(frozen=True)
class ArmMetrics:
    name: str
    answers: int
    ttft_p50: float | None
    ttft_p95: float | None
    planner_calls_max: int
    cost_per_1000_usd: float | None
    coverage: float | None


def _ttft(result: QuestionResult) -> float | None:
    answer = result.answer
    return answer.first_text_seconds if answer else None


def _core_found(result: QuestionResult) -> list[int]:
    if result.answer is None or result.answer.search is None:
        return []
    return sorted({n for call in result.answer.search.tool_calls for n in call.articles})


def _per_1000(costs: Sequence[float]) -> float | None:
    average = mean(costs)
    return None if average is None else average * 1000


def arm_metrics(name: str, report: Report) -> ArmMetrics:
    results = [r for r in report.results if r.answer is not None]
    answers: list[AnswerRecord] = [r.answer for r in results if r.answer is not None]
    ttfts = [t for t in (_ttft(r) for r in results) if t is not None]
    costs = [a.cost_usd for a in answers if a.cost_usd is not None]
    covered = [c for c in (coverage(r.core, _core_found(r)) for r in results) if c is not None]
    calls = [a.search.planner_calls for a in answers if a.search is not None]
    return ArmMetrics(
        name=name,
        answers=len(answers),
        ttft_p50=quantile(ttfts, 0.5),
        ttft_p95=quantile(ttfts, 0.95),
        planner_calls_max=max(calls, default=0),
        cost_per_1000_usd=_per_1000(costs),
        coverage=mean(covered) if covered else None,
    )


def paired_gain(a: Report, c: Sequence[Report]) -> float | None:
    """Median over questions of (A minus the mean of the C runs), in seconds."""
    gains: list[float] = []
    arm_a = {r.id: _ttft(r) for r in a.results}
    runs = [{r.id: _ttft(r) for r in report.results} for report in c]
    for question_id, base in arm_a.items():
        others = [run.get(question_id) for run in runs]
        values = [v for v in others if v is not None]
        if base is None or not values:
            continue
        gains.append(base - sum(values) / len(values))
    return statistics.median(gains) if gains else None


def criteria(
    a: ArmMetrics, c1: ArmMetrics, c2: ArmMetrics, gain: float | None, c_calls: Sequence[int]
) -> list[tuple[str, bool | None, str]]:
    """(name, passes, detail). None means not decidable from what is here."""
    p50_ok = all(
        m.ttft_p50 is not None
        and a.ttft_p50 is not None
        and m.ttft_p50 <= a.ttft_p50 - MIN_P50_GAIN_S
        for m in (c1, c2)
    )
    gain_ok = None if gain is None else gain >= MIN_P50_GAIN_S
    p95_ok = all(
        m.ttft_p95 is not None
        and a.ttft_p95 is not None
        and m.ttft_p95 <= a.ttft_p95 + MAX_P95_EXCESS_S
        for m in (c1, c2)
    )
    cost_ok: bool | None = None
    costs = [c1.cost_per_1000_usd, c2.cost_per_1000_usd]
    if a.cost_per_1000_usd and all(cost is not None for cost in costs):
        worst = max(cost for cost in costs if cost is not None)
        cost_ok = worst <= MAX_COST_RATIO * a.cost_per_1000_usd
    calls_ok = bool(c_calls) and max(c_calls) <= MAX_PLANNER_CALLS
    return [
        (
            "1 TTFT p50 của C1 và C2 thấp hơn A ≥ 2,0 s",
            p50_ok,
            f"A {a.ttft_p50}, C1 {c1.ttft_p50}, C2 {c2.ttft_p50}",
        ),
        ("1b trung vị hiệu từng câu (A − C) ≥ 2,0 s", gain_ok, f"{gain}"),
        (
            "2 TTFT p95 của C không cao hơn A quá 0,6 s",
            p95_ok,
            f"A {a.ttft_p95}, C1 {c1.ttft_p95}, C2 {c2.ttft_p95}",
        ),
        (
            "4 chi phí/1000 câu ≤ 1,1 × A",
            cost_ok,
            f"A {a.cost_per_1000_usd}, C1 {c1.cost_per_1000_usd}, C2 {c2.cost_per_1000_usd}",
        ),
        ("5 không câu nào quá 2 lời gọi planner", calls_ok, f"tối đa {max(c_calls, default=0)}"),
        ("3 hành vi và điểm mềm (judge)", None, "chờ chấm judge: A và C1"),
    ]
