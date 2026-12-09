"""Judge the reports of `agentic_run` and write the comparison.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.agentic_score OUT REPORT...
(report names inside eval/reports; one of the conditions must be `dense`). Judging resumes
where it stopped.
"""

import argparse
import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.providers import build_judge_llm, deepseek_price
from eval.judge.cases import CaseSource
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import JudgeRecord, read_records, run_passes
from eval.runners.agentic_report import ConditionRun, render
from eval.runners.dev_run import EVAL_DIR
from eval.runners.oracle_score import REPORTS, score
from eval.runners.report import Report
from ports.errors import BudgetExceededError

logger = logging.getLogger("eval.agentic_score")

JUDGE_DIR = REPORTS / "agentic-judge"
LEDGER = EVAL_DIR.parent / "data/cache/judge_ablation_usage.json"
MAX_USD = 0.8


@dataclass(frozen=True)
class _Judged:
    run: ConditionRun
    records: list[JudgeRecord]


async def _judge(judge: LLMJudge, name: str) -> _Judged:
    source = CaseSource(REPORTS / name)
    cases = {i: source.case(i) for i, r in source.results.items() if r.answer}
    out = JUDGE_DIR / name.replace(".json", ".jsonl")
    failures = await run_passes(judge, cases, out, provider="cerebras", run_report=name, passes=1)
    for failure in failures:
        logger.error("%s: %s", name, failure)
    records = read_records(out)
    report = Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
    condition = name.removeprefix("dev-agentic-").split("-run")[0]
    return _Judged(ConditionRun(condition, report, score(name, records)), records)


async def run(names: Sequence[str]) -> str:
    settings = Settings(max_judge_usd=MAX_USD, judge_ledger_file=LEDGER)
    llm, meter = build_judge_llm(settings)
    judge = LLMJudge(llm)
    JUDGE_DIR.mkdir(exist_ok=True)
    try:
        judged = [await _judge(judge, name) for name in names]
    except BudgetExceededError as exc:
        raise SystemExit(f"stopped at the cap: {exc}") from None
    records = [r for j in judged for r in j.records]
    points = [p for r in records for p in r.judgement.key_points]
    footer = (
        f"Judge `{llm.model_id}`: {len(records)} câu trả lời, "
        f"{sum(r.input_tokens for r in records)} token vào, "
        f"{sum(r.output_tokens for r in records)} token ra, sổ {meter.session_usd:.3f} USD, "
        f"`evidence_invalid` {sum(p.evidence_invalid for p in points)}/{len(points)}."
    )
    price = deepseek_price(settings)
    return render([j.run for j in judged], lambda i, o: price.cost(i, o, 1.0), footer)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("reports", nargs="+")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    page = asyncio.run(run([Path(name).name for name in args.reports]))
    args.out.write_text(page, encoding="utf-8")
    logger.info("wrote %s", args.out)


if __name__ == "__main__":
    main()
