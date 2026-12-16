"""plan_once measurement on the 44 dev questions: the search-only gate, then arms A, C1, C2
back to back per question, then the control R (planner_round_cap_2). The judge grades A and C1
afterwards, with `eval.runners.judge_run`.

From apps/api (PYTHONPATH=.:../..). Without --run it only prints the plan:
    uv run python -m eval.runners.planner_arch_ab --estimate-usd 0.7
    uv run python -m eval.runners.planner_arch_ab --run --max-usd 0.85 --session-cap-usd 4.15

Stops: the gate (coverage drop), a provider error (no retry), the budget cap, and peak DeepSeek
hours (checked before each question, so the question in progress finishes). Every stop keeps
what was done; reports are partial and say why.
"""

import argparse
import asyncio
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from adapters.providers.usage import Caps
from app.composition import Container, build_container
from app.config import Settings
from app.providers import deepseek_price
from eval.runners.dataset import DevQuestion
from eval.runners.dev_run import git_commit
from eval.runners.planner_arch_arms import ARMS, TRIO, Arm, arm_settings, trio_order
from eval.runners.planner_arch_gate import GateRecord, gate_stops, mean_coverage, search_only
from eval.runners.report import QuestionResult, Report
from eval.runners.shipping_run import (
    REPORTS_DIR,
    build_report,
    dev_questions,
    one_question,
    shipping_settings,
)
from eval.runners.tracing import Traced, traced
from ingestion.index.law_index import index_law
from ports.errors import BudgetExceededError, PortError

logger = logging.getLogger("eval.planner_arch")
# Generator (DeepSeek) cost of the whole plan, from the step-1 estimate (0.56 USD for 47 questions
# and three arms, plus the gate and the control). The balance is checked against it before any run.
ESTIMATE_USD = 0.7
DEFAULT_SESSION_CAP_USD = 4.15
C_ARMS: tuple[Arm, ...] = ("C1", "C2")


def _peak(settings: Settings, now: datetime) -> bool:
    # The price table reads UTC hours: peak is 01-03 and 06-09 UTC on weekdays (08:00-10:59
    # and 13:00-16:59 in Vietnam).
    return deepseek_price(settings).multiplier(now.astimezone(UTC)) > 1


def _ready(settings: Settings, container: Container) -> None:
    if git_commit().endswith("-dirty"):
        raise SystemExit("commit first: the arms must be of one known commit")
    if _peak(settings, container.clock.now()):
        raise SystemExit("peak hours: DeepSeek is at double price; run off-peak")


def _save(
    container: Container,
    settings: Settings,
    arm: Arm,
    results: list[QuestionResult],
    stopped: str | None,
) -> Path:
    report: Report = build_report(container, arm_settings(settings, arm), results, "dev")
    report.stopped_early = stopped
    report.config.agent = f"{report.config.agent}; arm {arm}"
    path = REPORTS_DIR / f"dev-planner-arch-{arm}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def _line(arm: Arm, stamp: str, result: QuestionResult) -> None:
    # One line per answer as soon as it is done, so that a stop loses nothing.
    path = REPORTS_DIR / f"dev-planner-arch-{arm}-{stamp}.jsonl"
    with path.open("a", encoding="utf-8") as out:
        out.write(result.model_dump_json() + "\n")


async def _gate(
    container: Container, settings: Settings, questions: Sequence[DevQuestion], stamp: str
) -> bool:
    """True when the gate passes. Search only: no answer, no judge."""
    records: dict[Arm, list[GateRecord]] = {"A": [], "C1": []}
    for arm in ("A", "C1"):
        run_with = traced(container, arm_settings(settings, arm))
        path = REPORTS_DIR / f"gate-planner-arch-{arm}-{stamp}.jsonl"
        for question in questions:
            record = await search_only(container, run_with, question)
            records[arm].append(record)
            with path.open("a", encoding="utf-8") as out:
                out.write(record.model_dump_json() + "\n")
    coverage_a = mean_coverage(records["A"])
    coverage_c = mean_coverage(records["C1"])
    logger.info("gate: search coverage A %s, C1 %s", coverage_a, coverage_c)
    return not gate_stops(coverage_a, coverage_c)


async def _ask(
    container: Container, runs: dict[Arm, Traced], question: DevQuestion, order: Sequence[Arm]
) -> dict[Arm, QuestionResult]:
    found: dict[Arm, QuestionResult] = {}
    for position, arm in enumerate(order, start=1):
        result = await one_question(container, runs[arm], question)
        if result.answer:
            result.answer.arm_position = position
        found[arm] = result
    return found


async def _pass(
    container: Container,
    settings: Settings,
    questions: Sequence[DevQuestion],
    arms: Sequence[Arm],
    stamp: str,
) -> tuple[dict[Arm, list[QuestionResult]], str | None]:
    """Each question for each arm in `arms`, in turns. Returns what was done and why it stopped."""
    runs = {arm: traced(container, arm_settings(settings, arm)) for arm in arms}
    results: dict[Arm, list[QuestionResult]] = {arm: [] for arm in arms}
    for index, question in enumerate(questions):
        if _peak(settings, container.clock.now()):
            return results, "peak hours: stopped before this question"
        order = trio_order(index) if arms == TRIO else _alternate(arms, index)
        try:
            found = await _ask(container, runs, question, order)
        except BudgetExceededError as exc:
            return results, f"budget: {exc}"
        except PortError as exc:
            # The message holds the HTTP status only, never the body; no retry.
            return results, f"provider error: {type(exc).__name__}: {str(exc)[:120]}"
        for arm, result in found.items():
            results[arm].append(result)
            _line(arm, stamp, result)
        logger.info("%s done, %.4f USD so far", question.id, container.meter.run.cost_usd)
    return results, None


def _alternate(arms: Sequence[Arm], index: int) -> tuple[Arm, ...]:
    # Two arms swap their order from one question to the next, so neither always goes first.
    return tuple(arms) if index % 2 == 0 else tuple(reversed(arms))


async def _prepare(settings: Settings, max_usd: float) -> tuple[Container, str]:
    caps = Caps(max_usd, settings.max_session_usd, settings.max_daily_neurons)
    container = build_container(settings, caps)
    _ready(settings, container)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    return container, f"{container.clock.now():%Y%m%dT%H%M%SZ}"


async def run_c_only(settings: Settings, max_usd: float) -> list[Path]:
    """C1 and C2 again on the current commit: no gate, no A, no control (the old numbers stand)."""
    container, stamp = await _prepare(settings, max_usd)
    questions = dev_questions(set())
    found, stop = await _pass(container, settings, questions, C_ARMS, stamp)
    return [_save(container, settings, arm, found[arm], stop) for arm in C_ARMS]


async def run(settings: Settings, max_usd: float) -> list[Path]:
    container, stamp = await _prepare(settings, max_usd)
    questions = dev_questions(set())
    if not await _gate(container, settings, questions, stamp):
        logger.info("gate failed: no answer was generated")
        return []
    trio, trio_stop = await _pass(container, settings, questions, TRIO, stamp)
    paths = [_save(container, settings, arm, found, trio_stop) for arm, found in trio.items()]
    if trio_stop is None:
        control, control_stop = await _pass(container, settings, questions, ("R",), stamp)
        paths += [_save(container, settings, "R", control["R"], control_stop)]
    return paths


def _spent_usd(settings: Settings) -> float:
    if settings.usage_ledger_file is None or not settings.usage_ledger_file.exists():
        raise SystemExit("no generator ledger: the session cap would not be enforced")
    return _Ledger.model_validate_json(
        settings.usage_ledger_file.read_text(encoding="utf-8")
    ).session_usd


class _Ledger(BaseModel):
    session_usd: float


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="really call the providers")
    parser.add_argument("--max-usd", type=float, help="cap of this invocation, with --run")
    parser.add_argument("--estimate-usd", type=float, default=ESTIMATE_USD)
    parser.add_argument("--balance-usd", type=float, required=True, help="DeepSeek balance now")
    parser.add_argument(
        "--c-only", action="store_true", help="only C1 and C2 again: no gate, no A, no control"
    )
    parser.add_argument("--session-cap-usd", type=float, default=DEFAULT_SESSION_CAP_USD)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = shipping_settings(profile="shipping_v2").model_copy(
        update={"max_session_usd": args.session_cap_usd}
    )
    spent = _spent_usd(settings)
    logger.info(
        "questions: %d; arms: %s; ledger spent %.4f USD; estimate %.2f USD; balance %.2f USD; "
        "session cap %.2f USD",
        len(dev_questions(set())),
        ", ".join(C_ARMS if args.c_only else ARMS),
        spent,
        args.estimate_usd,
        args.balance_usd,
        args.session_cap_usd,
    )
    if args.estimate_usd > args.balance_usd:
        raise SystemExit("the estimate is over the DeepSeek balance: top up first")
    if spent + args.estimate_usd > args.session_cap_usd:
        raise SystemExit("the estimate is over the session cap: nothing was called")
    if not args.run:
        logger.info("Not run. Start it with --run --max-usd ... once the plan is accepted.")
        return
    if args.max_usd is None:
        raise SystemExit("--run needs --max-usd")
    runner = run_c_only if args.c_only else run
    for path in asyncio.run(runner(settings, args.max_usd)):
        logger.info("saved %s", path.name)


if __name__ == "__main__":
    main()
