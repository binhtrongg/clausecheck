"""Grade a saved shipping report with the judge, without generating anything again.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.shipping_score REPORT.json
Judging resumes where it stopped. Writes REPORT.md next to the report.
"""

import argparse
import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.providers import build_judge_llm
from eval.judge.cases import CaseSource
from eval.judge.identity import JudgeRefused, file_suffix, judge_identity
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import read_records, run_passes
from eval.runners.dev_run import EVAL_DIR
from eval.runners.judge_common import add_allow_new_judge, checked_dir
from eval.runners.oracle_score import score
from eval.runners.report import Report
from eval.runners.shipping_report import Judged, render
from ports.errors import BudgetExceededError

logger = logging.getLogger("eval.shipping_score")

REPORTS = EVAL_DIR / "reports"
JUDGE_DIR = REPORTS / "shipping-judge"
LEDGER_DIR = EVAL_DIR.parent / "data/cache"
# One ledger and cap per graded report, apart from the generator's session budget.
# Raised from 0.15 to 0.25 to cover the 46-question heldout_v2 set (~0.115 USD est. + margin).
MAX_JUDGE_USD = 0.25


@dataclass(frozen=True)
class Page:
    text: str
    # Next to the report; another judge's page never overwrites the baseline's.
    file_name: str


async def run(
    name: str,
    estimated_usd: float | None,
    split: str = "dev",
    *,
    allow_new_judge: bool = False,
    golden_dir: Path | None = None,
) -> Page:
    judge = judge_identity(Settings())
    report = Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
    try:
        directory, warnings = checked_dir(JUDGE_DIR, judge, [report], allow=allow_new_judge)
    except JudgeRefused as exc:
        raise SystemExit(str(exc)) from None
    ledger = LEDGER_DIR / f"judge_{name.removesuffix('.json')}{file_suffix(judge)}.json"
    settings = Settings(max_judge_usd=MAX_JUDGE_USD, judge_ledger_file=ledger)
    llm, meter = build_judge_llm(settings)
    source = CaseSource(REPORTS / name, golden_dir=golden_dir, split=split)
    cases = {i: source.case(i) for i, r in source.results.items() if r.answer}
    directory.mkdir(exist_ok=True)
    out = directory / name.replace(".json", ".jsonl")
    try:
        failures = await run_passes(
            LLMJudge(llm), cases, out, provider=judge.provider, run_report=name, passes=1
        )
    except BudgetExceededError as exc:
        raise SystemExit(f"stopped at the judge cap: {exc}") from None
    for failure in failures:
        logger.error("%s: %s", name, failure)
    records = read_records(out)
    report.config.judge = judge.id
    judged = Judged(
        score(name, records, split, golden_dir),
        {r.question_id: r for r in records},
        source.group_b_checks(),
    )
    text = render(report, judged, estimated_usd, meter.session_usd)
    if warnings:
        text = f"**{warnings[0]}**\n\n{text}"
    return Page(text, name.replace(".json", f"{file_suffix(judge)}.md"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--estimated-usd", type=float)
    parser.add_argument("--split", choices=["dev", "test", "heldout_v2"], default="dev")
    parser.add_argument("--dir", type=Path, default=None, help="golden set directory")
    add_allow_new_judge(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    page = asyncio.run(
        run(
            args.report.name,
            args.estimated_usd,
            args.split,
            allow_new_judge=args.allow_new_judge,
            golden_dir=args.dir,
        )
    )
    target = REPORTS / page.file_name
    target.write_text(page.text, encoding="utf-8")
    logger.info("wrote %s", target.name)


if __name__ == "__main__":
    main()
