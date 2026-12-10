"""Grade saved answer reports with the configured judge: paced, resumable, unattended.

From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.judge_run REPORT.json [REPORT.json ...] --dry-run
    uv run python -m eval.runners.judge_run REPORT.json [REPORT.json ...]
Run the same command again to continue: graded samples are skipped. Each sample is graded
once (one pass). Report names are looked up in eval/reports.
"""

import argparse
import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from eval.judge.cases import CaseSource
from eval.judge.identity import JudgeIdentity, JudgeRefused
from eval.judge.llm_judge import MAX_EVIDENCE_RETRIES, MAX_PARSE_RETRIES
from eval.judge.pool import Item, Store, pending
from eval.judge.run_report import GradedReport, render
from eval.judge.runs import read_records
from eval.runners.dev_run import EVAL_DIR
from eval.runners.judge_common import (
    RunOptions,
    add_run_arguments,
    checked_dir,
    grade,
    judge_llm,
    judge_settings,
    run_options,
)
from eval.runners.report import Report

logger = logging.getLogger("eval.judge_run")

REPORTS = EVAL_DIR / "reports"


@dataclass(frozen=True)
class Plan:
    directory: Path
    warnings: Sequence[str]
    reports: dict[str, Report]
    items: list[Item]


def plan(names: Sequence[str], judge: JudgeIdentity, *, allow: bool) -> Plan:
    reports = {
        name: Report.model_validate_json((REPORTS / name).read_text(encoding="utf-8"))
        for name in names
    }
    base = REPORTS / "run-judge"
    directory, warnings = checked_dir(base, judge, list(reports.values()), allow=allow)
    items = []
    for name, report in reports.items():
        source = CaseSource(REPORTS / name, split=report.config.split)
        store = Store(directory / name.replace(".json", ".jsonl"))
        items += [
            Item(store, name, i, source.case(i)) for i, r in source.results.items() if r.answer
        ]
    return Plan(directory, warnings, reports, items)


def _call_seconds(items: Sequence[Item], settings: Settings) -> tuple[float, str]:
    stores = {item.store for item in items}
    seen = [r.seconds / max(r.attempts, 1) for s in stores for r in read_records(s.records)]
    if seen:
        return sum(seen) / len(seen), "đo từ kết quả đã có"
    return settings.judge_assumed_call_s, "giả định, chưa đo"


def dry_run(planned: Plan, left: list[Item], settings: Settings, options: RunOptions) -> list[str]:
    done = sum(item.question_id in item.store.done() for item in planned.items)
    seconds, source = _call_seconds(planned.items, settings)
    interval, workers = options.interval_s, options.concurrency
    if settings.judge_provider != "openai_compatible":
        # That adapter sends one request at a time, spaced for its own limit.
        interval, workers = max(interval, settings.judge_min_interval_s), 1
    estimate = len(left) * max(interval, seconds / workers)
    most = 1 + MAX_PARSE_RETRIES + MAX_EVIDENCE_RETRIES
    return [
        f"Mẫu: {len(planned.items)}; đã có kết quả: {done}; sẽ chấm: {len(left)} (1 lượt/mẫu).",
        f"Số lời gọi judge: {len(left)}, tối đa {len(left) * most} nếu mẫu nào cũng phải sửa "
        "JSON hoặc dẫn chứng (không tính thử lại do 429).",
        f"Ước tính khoảng {estimate / 60:.0f} phút ({workers} luồng, cách nhau ≥ {interval:g} s, "
        f"{seconds:.0f} s mỗi lời gọi, {source}).",
    ]


def write_pages(planned: Plan, judge: JudgeIdentity) -> int:
    """One page per report; returns the number of judge errors still standing."""
    errors = 0
    warning = planned.warnings[0] if planned.warnings else None
    for name, report in planned.reports.items():
        items = [item for item in planned.items if item.run_report == name]
        store = Store(planned.directory / name.replace(".json", ".jsonl"))
        graded = GradedReport(
            name=name,
            report=report,
            cases={item.question_id: item.case for item in items},
            records={r.question_id: r for r in read_records(store.records)},
            failed=store.failed(),
            warning=warning,
        )
        errors += len(graded.failed)
        store.records.with_suffix(".md").write_text(render(graded, judge), encoding="utf-8")
    return errors


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", help="answer reports in eval/reports")
    parser.add_argument("--dry-run", action="store_true", help="count only, call nothing")
    parser.add_argument("--retry-failed-only", action="store_true")
    add_run_arguments(parser)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings, judge = judge_settings(args.max_usd)
    try:
        names = [Path(name).name for name in args.reports]
        planned = plan(names, judge, allow=args.allow_new_judge)
    except JudgeRefused as exc:
        raise SystemExit(str(exc)) from None
    left = pending(planned.items, failed_only=args.retry_failed_only)
    options = run_options(args, settings)
    logger.info("Judge: %s; kết quả ở %s", judge.id, planned.directory)
    for warning in planned.warnings:
        logger.warning("%s", warning)
    if args.dry_run:
        for line in dry_run(planned, left, settings, options):
            logger.info("%s", line)
        return
    run = grade(judge_llm(settings), judge, left, planned.directory, options)
    finished = asyncio.run(run)
    for line in finished.summary(write_pages(planned, judge)):
        logger.info("%s", line)


if __name__ == "__main__":
    main()
