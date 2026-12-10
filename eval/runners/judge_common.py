"""What the commands that call the judge share: choosing it safely and pacing a long run."""

import argparse
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import Settings
from app.providers import build_judge_llm
from eval.judge.identity import (
    JudgeIdentity,
    check_frozen,
    ensure_single_judge,
    judge_dir,
    judge_identity,
)
from eval.judge.pacing import Pacer, Quota, RetryPolicy, Timer
from eval.judge.pool import Item, Outcome, Pool
from eval.runners.report import Report
from ports.llm_client import LLMClient

logger = logging.getLogger("eval.judge_run")


def add_allow_new_judge(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--allow-new-judge",
        action="store_true",
        help="regrade a frozen set with another judge; not comparable with older reports",
    )


def add_run_arguments(parser: argparse.ArgumentParser) -> None:
    add_allow_new_judge(parser)
    parser.add_argument("--concurrency", type=int)
    parser.add_argument("--min-interval", type=float, help="seconds between two calls")
    parser.add_argument("--max-retries", type=int, help="per sample")
    parser.add_argument("--max-wait-total", type=float, help="seconds of waiting, in all")
    parser.add_argument("--max-usd", type=float, help="cap of a priced judge")


def checked_dir(
    base: Path, judge: JudgeIdentity, reports: list[Report], *, allow: bool
) -> tuple[Path, list[str]]:
    """The directory of this judge's results, after every refusal; creates nothing."""
    warnings = []
    for report in reports:
        config = report.config
        if warning := check_frozen(judge, config.split, config.agent, allow=allow):
            warnings.append(warning)
    directory = judge_dir(base, judge)
    ensure_single_judge(directory, judge)
    return directory, warnings


@dataclass(frozen=True)
class RunOptions:
    concurrency: int
    interval_s: float
    max_wait_s: float | None
    policy: RetryPolicy


def run_options(args: argparse.Namespace, settings: Settings) -> RunOptions:
    def pick[Value: (int, float)](given: Value | None, default: Value) -> Value:
        return default if given is None else given

    return RunOptions(
        concurrency=pick(args.concurrency, settings.judge_concurrency),
        interval_s=pick(args.min_interval, settings.judge_run_interval_s),
        max_wait_s=args.max_wait_total,
        policy=RetryPolicy(
            max_retries=pick(args.max_retries, settings.judge_max_retries),
            backoff_s=settings.judge_backoff_s,
            max_backoff_s=settings.judge_max_backoff_s,
            quota_streak=settings.judge_quota_streak,
            quota_pause_s=settings.judge_quota_pause_s,
        ),
    )


def write_status(directory: Path, state: str, until: datetime | None = None) -> None:
    status = {"state": state, "until": until.isoformat() if until else None}
    text = json.dumps(status, ensure_ascii=False) + "\n"
    (directory / "status.json").write_text(text, encoding="utf-8")


@dataclass(frozen=True)
class Finished:
    outcome: Outcome
    rate_limits: int
    waited_s: float

    def summary(self, errors_left: int) -> list[str]:
        lines = [
            f"Chấm xong lần này: {self.outcome.graded}; lỗi judge còn lại: {errors_left}; "
            f"số lần 429: {self.rate_limits}; tổng thời gian chờ: {self.waited_s:.0f} s."
        ]
        if self.outcome.stopped:
            lines.append(f"Dừng sớm: {self.outcome.stopped}. Chạy lại lệnh để chấm tiếp.")
        return lines


async def grade(
    llm: LLMClient,
    judge: JudgeIdentity,
    items: list[Item],
    directory: Path,
    options: RunOptions,
    timer: Timer | None = None,
) -> Finished:
    def paused(seconds: float) -> None:
        until = datetime.now(UTC) + timedelta(seconds=seconds)
        write_status(directory, "đang chờ quota", until)
        logger.info("đang chờ quota %.0f phút", seconds / 60)

    quota = Quota(options.policy, paused, lambda: write_status(directory, "running"))
    pacer = Pacer(options.interval_s, options.max_wait_s, timer or Timer())
    directory.mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240 - one local call
    write_status(directory, "running")
    outcome = await Pool(llm, judge, pacer, quota, options.concurrency).run(items)
    write_status(directory, "stopped" if outcome.stopped else "done")
    return Finished(outcome, quota.hits, pacer.waited_s)


def judge_settings(max_usd: float | None) -> tuple[Settings, JudgeIdentity]:
    settings = Settings() if max_usd is None else Settings(max_judge_usd=max_usd)
    return settings, judge_identity(settings)


def judge_llm(settings: Settings) -> LLMClient:
    # The run does the retrying, so that Retry-After, the 429 count and the wait limit hold.
    llm, _ = build_judge_llm(settings, retry_inside=False)
    return llm
