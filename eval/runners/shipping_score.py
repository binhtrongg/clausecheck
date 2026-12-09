"""Grade a saved shipping report with the judge, without generating anything again.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.shipping_score REPORT.json
Judging resumes where it stopped. Writes REPORT.md next to the report.
"""

import argparse
import asyncio
import logging
from pathlib import Path

from app.config import Settings
from app.providers import build_judge_llm
from eval.judge.cases import CaseSource
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import read_records, run_passes
from eval.runners.dev_run import EVAL_DIR
from eval.runners.oracle_score import score
from eval.runners.report import Report
from eval.runners.shipping_report import Judged, render
from ports.errors import BudgetExceededError

logger = logging.getLogger("eval.shipping_score")

REPORTS = EVAL_DIR / "reports"
JUDGE_DIR = REPORTS / "shipping-judge"
LEDGER_DIR = EVAL_DIR.parent / "data/cache"
# One ledger and cap per graded report, apart from the generator's session budget.
MAX_JUDGE_USD = 0.15


async def run(name: str, estimated_usd: float | None, split: str = "dev") -> str:
    ledger = LEDGER_DIR / f"judge_{name.removesuffix('.json')}.json"
    settings = Settings(max_judge_usd=MAX_JUDGE_USD, judge_ledger_file=ledger)
    llm, meter = build_judge_llm(settings)
    source = CaseSource(REPORTS / name, split=split)
    cases = {i: source.case(i) for i, r in source.results.items() if r.answer}
    JUDGE_DIR.mkdir(exist_ok=True)
    out = JUDGE_DIR / name.replace(".json", ".jsonl")
    try:
        failures = await run_passes(
            LLMJudge(llm), cases, out, provider="cerebras", run_report=name, passes=1
        )
    except BudgetExceededError as exc:
        raise SystemExit(f"stopped at the judge cap: {exc}") from None
    for failure in failures:
        logger.error("%s: %s", name, failure)
    records = read_records(out)
    report = Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
    report.config.judge = llm.model_id
    judged = Judged(score(name, records, split), {r.question_id: r for r in records})
    return render(report, judged, estimated_usd, meter.session_usd)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--estimated-usd", type=float)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    page = asyncio.run(run(args.report.name, args.estimated_usd, args.split))
    target = REPORTS / args.report.name.replace(".json", ".md")
    target.write_text(page, encoding="utf-8")
    logger.info("wrote %s", target.name)


if __name__ == "__main__":
    main()
