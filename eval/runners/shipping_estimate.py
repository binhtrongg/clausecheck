"""What a dev run on the shipping profile would cost, worked out without calling anything."""

import json
import logging
import statistics
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

logger = logging.getLogger("eval.shipping_estimate")

# The planner-loop runs saved as `dev-agentic-plan-v0-*.json` are the best measure of a
# question's cost; the decision log gives 2.62 USD for 1000 answers (plan-v0, cap 3) when the
# reports are not at hand. The shipping profile adds the calculators to the planner's tools and
# the answer is streamed, so the real figure may differ.
DECISION_LOG_USD_PER_ANSWER = 2.62 / 1000
REPORT_PATTERN = "dev-agentic-plan-v0-*.json"
# The most a run may spend, whatever is asked for: the owner's limit for this run.
HARD_CAP_USD = 0.4
# The judge (Cerebras) is billed apart: its mean per case in the saved judge records of the
# oracle and agentic comparisons (0.0020 USD, 0.0071 at most). Streaming answers are about as
# long, so the mean is used with a margin.
JUDGE_USD_PER_CASE = 0.0025
# Attachments of the dev set are Markdown text: nothing to read by OCR, so it costs nothing.
OCR_USD = 0.0


class _Answer(BaseModel):
    cost_usd: float | None = None


class _Result(BaseModel):
    answer: _Answer | None = None


class _Report(BaseModel):
    results: list[_Result]


class _Ledger(BaseModel):
    session_usd: float = 0.0


@dataclass(frozen=True)
class Estimate:
    questions: int
    usd_per_answer: float
    source: str
    answers_usd: float
    judge_usd: float
    ocr_usd: float
    cap_usd: float
    session_spent_usd: float
    session_cap_usd: float | None

    @property
    def total_usd(self) -> float:
        return self.answers_usd + self.judge_usd + self.ocr_usd

    @property
    def within_cap(self) -> bool:
        return self.total_usd <= self.cap_usd

    @property
    def session_blocks(self) -> bool:
        """True when the session cap would stop the first call."""
        cap = self.session_cap_usd
        # The judge has its own ledger, so only the generator side counts here.
        return cap is not None and self.session_spent_usd + self.answers_usd > cap


def average_cost(reports_dir: Path) -> tuple[float, str]:
    """Mean cost of an answer in the saved plan-v0 reports, else the decision log's figure."""
    costs: list[float] = []
    for path in sorted(reports_dir.glob(REPORT_PATTERN)):
        report = _Report.model_validate(json.loads(path.read_text(encoding="utf-8")))
        costs += [
            r.answer.cost_usd for r in report.results if r.answer and r.answer.cost_usd is not None
        ]
    if costs:
        return statistics.mean(costs), f"mean of {len(costs)} saved plan-v0 answers"
    return (
        DECISION_LOG_USD_PER_ANSWER,
        "docs/rag-decision-log.md (plan-v0, cap 3), no saved reports",
    )


def session_spent(ledger_file: Path | None) -> float:
    if ledger_file is None or not ledger_file.exists():
        return 0.0
    return _Ledger.model_validate_json(ledger_file.read_text(encoding="utf-8")).session_usd


def estimate(
    questions: int,
    reports_dir: Path,
    ledger_file: Path | None,
    session_cap_usd: float | None,
    cap_usd: float = HARD_CAP_USD,
) -> Estimate:
    per_answer, source = average_cost(reports_dir)
    return Estimate(
        questions=questions,
        usd_per_answer=per_answer,
        source=source,
        answers_usd=questions * per_answer,
        judge_usd=questions * JUDGE_USD_PER_CASE,
        ocr_usd=OCR_USD,
        cap_usd=min(cap_usd, HARD_CAP_USD),
        session_spent_usd=session_spent(ledger_file),
        session_cap_usd=session_cap_usd,
    )


def describe(found: Estimate) -> str:
    lines = [
        f"questions:        {found.questions}",
        f"cost per answer:  {found.usd_per_answer:.5f} USD ({found.source})",
        f"answers:          {found.answers_usd:.4f} USD",
        f"judge (Cerebras): {found.judge_usd:.4f} USD ({JUDGE_USD_PER_CASE} per case)",
        f"OCR:              {found.ocr_usd:.4f} USD (attachments are text files)",
        f"estimate in all:  {found.total_usd:.4f} USD",
        f"hard cap:         {found.cap_usd:.2f} USD for the run: "
        + ("estimate is under it" if found.within_cap else "ESTIMATE IS OVER IT"),
    ]
    if found.session_cap_usd is not None:
        lines.append(
            f"session ledger:   {found.session_spent_usd:.4f} USD spent of {found.session_cap_usd} "
            + (
                "(the cap would stop the first call: raise it first)"
                if found.session_blocks
                else ""
            )
        )
    return "\n".join(lines)
