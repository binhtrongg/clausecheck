"""The numbers of one arm of the latency comparison, from its report and judgements."""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from agent.calc_signal import needs_calculation
from eval.judge.runs import JudgeRecord
from eval.runners.oracle_score import Scored
from eval.runners.report import AnswerRecord, QuestionResult, Report

CALC_PREFIX = "calc_"


def quantile(values: Sequence[float], share: float) -> float | None:
    """Nearest rank, as the shipping report does it."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]


def mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def tokens(answer: AnswerRecord) -> tuple[int, int, int, int]:
    """Input, cached input, output and reasoning tokens of every call of one question."""
    calls = answer.calls
    return (
        sum(c.input_tokens or 0 for c in calls),
        sum(c.cached_tokens or 0 for c in calls),
        sum(c.output_tokens or 0 for c in calls),
        sum(c.reasoning_tokens or 0 for c in calls),
    )


def cited_articles(answer: AnswerRecord) -> set[int]:
    # Citations are saved as "Điều 25" or "Điều 25 khoản 2".
    return {int(text.split()[1]) for text in answer.citations}


@dataclass(frozen=True)
class Arm:
    name: str
    report: Report
    scores: dict[str, Scored]
    records: dict[str, JudgeRecord]

    @property
    def answers(self) -> list[tuple[QuestionResult, AnswerRecord]]:
        return [(r, r.answer) for r in self.report.results if r.answer]

    def answer(self, question_id: str) -> AnswerRecord | None:
        return next((a for r, a in self.answers if r.id == question_id), None)

    def only(self, question_ids: Sequence[str]) -> "Arm":
        """The same arm over some of its questions."""
        results = [r for r in self.report.results if r.id in question_ids]
        report = self.report.model_copy(update={"results": results})
        scores = {k: v for k, v in self.scores.items() if k in question_ids}
        return replace(self, report=report, scores=scores)

    def values(self, pick: Callable[[AnswerRecord], float | None]) -> list[float]:
        return [value for _, a in self.answers if (value := pick(a)) is not None]

    def first_text(self, share: float) -> float | None:
        return quantile(self.values(lambda a: a.first_text_seconds), share)

    def input_tokens(self) -> float | None:
        return mean(self.values(lambda a: tokens(a)[0]))

    def usd_per_thousand(self) -> float | None:
        cost = mean(self.values(lambda a: a.cost_usd))
        return None if cost is None else cost * 1000

    def behavior_ok(self) -> int:
        return sum(s.behavior_ok for s in self.scores.values())

    def soft(self) -> float | None:
        return mean([s.soft for s in self.scores.values()])

    def violating(self) -> set[str]:
        return {question for question, s in self.scores.items() if s.violations}

    def coverage(self, *, cited: bool) -> float | None:
        """Mean share of the expected articles that were cited, or were in the context."""
        shares = []
        for result, answer in self.answers:
            wanted = set(result.expected)
            if wanted:
                found = cited_articles(answer) if cited else set(answer.context)
                shares.append(len(wanted & found) / len(wanted))
        return mean(shares)

    def stop_reasons(self) -> Counter[str]:
        return Counter(a.search.stop_reason for _, a in self.answers if a.search)

    def calc_signal_misses(self) -> list[str]:
        """Questions where the planner called a calculator but the signal said no question
        of this kind: with `calc_schema_on_demand` it would not have been offered one."""
        return [
            r.id
            for r, a in self.answers
            if a.search
            and any(c.name.startswith(CALC_PREFIX) for c in a.search.tool_calls)
            and not needs_calculation(r.question)
        ]
