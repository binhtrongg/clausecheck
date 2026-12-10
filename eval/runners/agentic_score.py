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
from eval.judge.identity import JudgeIdentity, JudgeRefused, file_suffix, judge_identity
from eval.judge.llm_judge import LLMJudge
from eval.judge.runs import JudgeRecord, read_records, run_passes
from eval.runners.agentic_report import ConditionRun, render
from eval.runners.dev_run import EVAL_DIR
from eval.runners.judge_common import add_allow_new_judge, checked_dir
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


@dataclass(frozen=True)
class _Grader:
    judge: LLMJudge
    identity: JudgeIdentity
    directory: Path


async def _judge(grader: _Grader, name: str) -> _Judged:
    source = CaseSource(REPORTS / name)
    cases = {i: source.case(i) for i, r in source.results.items() if r.answer}
    out = grader.directory / name.replace(".json", ".jsonl")
    failures = await run_passes(
        grader.judge, cases, out, provider=grader.identity.provider, run_report=name, passes=1
    )
    for failure in failures:
        logger.error("%s: %s", name, failure)
    records = read_records(out)
    report = Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
    condition = name.removeprefix("dev-agentic-").split("-run")[0]
    return _Judged(ConditionRun(condition, report, score(name, records)), records)


async def run(names: Sequence[str], *, allow_new_judge: bool = False) -> str:
    identity = judge_identity(Settings())
    reports = [
        Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8")) for name in names
    ]
    try:
        directory, warnings = checked_dir(JUDGE_DIR, identity, reports, allow=allow_new_judge)
    except JudgeRefused as exc:
        raise SystemExit(str(exc)) from None
    ledger = LEDGER.with_stem(LEDGER.stem + file_suffix(identity))
    settings = Settings(max_judge_usd=MAX_USD, judge_ledger_file=ledger)
    llm, meter = build_judge_llm(settings)
    grader = _Grader(LLMJudge(llm), identity, directory)
    directory.mkdir(exist_ok=True)
    try:
        judged = [await _judge(grader, name) for name in names]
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
    page = render([j.run for j in judged], lambda i, o: price.cost(i, o, 1.0), footer)
    head = [f"Judge: `{identity.id}`", *(f"**{warning}**" for warning in warnings[:1])]
    return "\n\n".join([*head, page])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("reports", nargs="+")
    add_allow_new_judge(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    names = [Path(name).name for name in args.reports]
    page = asyncio.run(run(names, allow_new_judge=args.allow_new_judge))
    args.out.write_text(page, encoding="utf-8")
    logger.info("wrote %s", args.out)


if __name__ == "__main__":
    main()
