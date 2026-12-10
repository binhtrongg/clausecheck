"""Grade samples an earlier judge has graded with the configured one, and compare the two.

From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.judge_agreement ../../eval/judge/set2/judge_outputs.jsonl
The old file is only read. The answer reports it names must be in eval/reports. Resumes where
it stopped.
"""

import argparse
import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from eval.judge.cases import CaseSource
from eval.judge.confusion import Pair, render
from eval.judge.identity import JudgeIdentity, JudgeRefused, file_suffix, graded_by
from eval.judge.pool import Item, Store, pending
from eval.judge.runs import JudgeRecord, read_records
from eval.runners.dev_run import EVAL_DIR
from eval.runners.judge_common import (
    add_run_arguments,
    checked_dir,
    grade,
    judge_llm,
    judge_settings,
    run_options,
)
from eval.runners.report import Report

logger = logging.getLogger("eval.judge_agreement")

REPORTS = EVAL_DIR / "reports"


@dataclass(frozen=True)
class Plan:
    old_judge: JudgeIdentity
    old: list[JudgeRecord]
    items: list[Item]
    directory: Path
    warnings: list[str]


def plan(old_file: Path, judge: JudgeIdentity, *, allow: bool) -> Plan:
    judges = graded_by(old_file)
    if len(judges) != 1:
        raise JudgeRefused(f"{old_file} must hold the results of exactly one judge")
    old = [r for r in read_records(old_file) if r.pass_no == 1]
    names = sorted({r.run_report for r in old})
    reports = {
        name: Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
        for name in names
    }
    base = REPORTS / "agreement-judge"
    directory, warnings = checked_dir(base, judge, list(reports.values()), allow=allow)
    items = []
    for name in names:
        source = CaseSource(REPORTS / name, split=reports[name].config.split)
        store = Store(directory / name.replace(".json", ".jsonl"))
        ids = [r.question_id for r in old if r.run_report == name]
        items += [Item(store, name, i, source.case(i)) for i in ids]
    return Plan(judges.pop(), old, items, directory, warnings)


def compare(planned: Plan, judge: JudgeIdentity) -> str:
    new = {
        (item.run_report, r.question_id): r
        for item in planned.items
        for r in read_records(item.store.records)
    }
    cases = {(item.run_report, item.question_id): item for item in planned.items}
    pairs: list[Pair] = []
    excluded: dict[str, str] = {}
    for old in planned.old:
        key = (old.run_report, old.question_id)
        if key in new:
            pairs.append((old, new[key], cases[key].case))
        else:
            failed = cases[key].store.failed()
            excluded[old.question_id] = failed.get(old.question_id, "chưa chấm")
    return render(pairs, (planned.old_judge, judge), excluded)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_records", type=Path, help="judge results of the old judge")
    add_run_arguments(parser)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings, judge = judge_settings(args.max_usd)
    try:
        planned = plan(args.old_records, judge, allow=args.allow_new_judge)
    except JudgeRefused as exc:
        raise SystemExit(str(exc)) from None
    for warning in planned.warnings:
        logger.warning("%s", warning)
    options = run_options(args, settings)
    run = grade(judge_llm(settings), judge, pending(planned.items), planned.directory, options)
    finished = asyncio.run(run)
    target = planned.directory / f"{args.old_records.stem}{file_suffix(judge)}.md"
    target.write_text(compare(planned, judge), encoding="utf-8")
    errors = sum(len(s.failed()) for s in {item.store for item in planned.items})
    for line in [*finished.summary(errors), f"Báo cáo: {target}"]:
        logger.info("%s", line)


if __name__ == "__main__":
    main()
