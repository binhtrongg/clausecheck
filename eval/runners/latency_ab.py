"""Baseline against the token/latency bundle on the dev questions: two baseline runs (to see
the run-to-run noise) and one bundle run, the three back to back for each question.

By default this only PRINTS what the runs would cost and stops. From apps/api
(PYTHONPATH=.:../..):
    uv run python -m eval.runners.latency_ab --reference DEV_REPORT.json         # estimate only
    uv run python -m eval.runners.latency_ab --reference DEV_REPORT.json \\
        --run --max-usd 0.45 --session-cap-usd CAP                              # after go-ahead
Then grade the A1 and B reports with `eval.runners.shipping_score`, and compare them with
`eval.runners.latency_ab_report`.
"""

import argparse
import asyncio
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from adapters.providers.usage import Caps
from app.composition import Container, build_container
from app.config import Settings
from app.providers import deepseek_price
from eval.runners.agentic_run import DEPTH
from eval.runners.dataset import DevQuestion
from eval.runners.dev_run import git_commit
from eval.runners.report import QuestionResult, Report
from eval.runners.shipping_estimate import JUDGE_USD_PER_CASE
from eval.runners.shipping_run import (
    REPORTS_DIR,
    SESSION_CAP_USD,
    build_report,
    dev_questions,
    one_question,
    shipping_settings,
)
from eval.runners.tracing import Traced, traced
from ingestion.index.law_index import index_law
from ports.errors import BudgetExceededError

logger = logging.getLogger("eval.latency_ab")

ARMS = ("A1", "A2", "B")
# A2 only measures the noise of time and tokens, so it is not graded.
JUDGED = ("A1", "B")
# The arms take turns at going first: the one that does pays for filling the prompt cache.
ORDERS = (("A1", "A2", "B"), ("A2", "B", "A1"), ("B", "A1", "A2"))
# Every flag of the change is given in both, so that a .env cannot blur the arms.
BASELINE: Mapping[str, bool | str | int | None] = {
    "dedupe_resent_articles": False,
    "parallel_tools": False,
    "calc_schema_on_demand": False,
    "stable_tool_list": False,
    "planner_round_cap_3": False,
    "planner_round_cap_2": False,
    "reasoning_planner_round1": "default",
    "reasoning_planner_later_rounds": "default",
    "reasoning_answer": "default",
    "reasoning_calc_fallback": "default",
    "calc_fallback_max_output_tokens": None,
    "tool_step_reasoning": "default",
}
BUNDLE: Mapping[str, bool | str | int | None] = {
    **BASELINE,
    "dedupe_resent_articles": True,
    "parallel_tools": True,
    "calc_schema_on_demand": True,
    "stable_tool_list": True,
    "planner_round_cap_3": True,
    "reasoning_calc_fallback": "none",
    "calc_fallback_max_output_tokens": 1000,
}


def arm_settings(base: Settings, arm: str) -> Settings:
    return base.model_copy(update=dict(BUNDLE if arm == "B" else BASELINE))


@dataclass(frozen=True)
class Estimate:
    questions: int
    usd_per_pass: float
    session_spent_usd: float

    @property
    def generation_usd(self) -> float:
        # The bundle is priced like the baseline: an upper figure.
        return len(ARMS) * self.usd_per_pass

    @property
    def judge_usd(self) -> float:
        return len(JUDGED) * self.questions * JUDGE_USD_PER_CASE

    def describe(self) -> str:
        return "\n".join(
            (
                f"questions: {self.questions}, runs: {len(ARMS)} ({', '.join(ARMS)})",
                f"generator: {self.usd_per_pass:.3f} USD a run (from the reference report), "
                f"{self.generation_usd:.3f} USD in all, off-peak",
                f"judge (Cerebras, its own ledger): about {self.judge_usd:.3f} USD",
                f"session ledger: {self.session_spent_usd:.4f} USD spent; the generator runs "
                f"bring it to about {self.session_spent_usd + self.generation_usd:.3f} USD",
            )
        )


class _Ledger(BaseModel):
    session_usd: float = 0.0


def estimate(reference: Path, ledger: Path | None, questions: int) -> Estimate:
    report = Report.model_validate_json(reference.read_text(encoding="utf-8"))
    usd = sum(r.answer.cost_usd or 0.0 for r in report.results if r.answer)
    if ledger is None or not ledger.exists():
        raise SystemExit(f"no session ledger at {ledger}: the session cap would not be enforced")
    spent = _Ledger.model_validate_json(ledger.read_text(encoding="utf-8")).session_usd
    return Estimate(questions, usd, spent)


def _check_ready(settings: Settings, container: Container, *, allow_peak: bool) -> None:
    if git_commit().endswith("-dirty"):
        raise SystemExit("commit first: the three runs must be of one known commit")
    if not allow_peak and deepseek_price(settings).multiplier(container.clock.now()) > 1:
        raise SystemExit("peak hours: run off-peak, or pass --allow-peak")


async def _question(
    container: Container, arms: Mapping[str, Traced], question: DevQuestion, order: Sequence[str]
) -> dict[str, QuestionResult]:
    found = {}
    for position, arm in enumerate(order, start=1):
        result = await one_question(container, arms[arm], question)
        if result.answer:
            result.answer.arm_position = position
        found[arm] = result
    return found


def _save(
    container: Container,
    settings: Settings,
    arm: str,
    results: list[QuestionResult],
    stopped: str | None,
) -> Path:
    report = build_report(container, arm_settings(settings, arm), results, "dev")
    report.stopped_early = stopped
    flags = {k: v for k, v in BUNDLE.items() if v != BASELINE[k]} if arm == "B" else {}
    report.config.agent = f"{report.config.agent}; arm {arm}, flags {flags}"
    path = REPORTS_DIR / f"dev-latency-{arm}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


async def run(settings: Settings, max_usd: float, *, allow_peak: bool) -> list[Path]:
    caps = Caps(max_usd, settings.max_session_usd, settings.max_daily_neurons)
    container = build_container(settings, caps)
    _check_ready(settings, container, allow_peak=allow_peak)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    arms = {arm: traced(container, arm_settings(settings, arm), fresh_queries=True) for arm in ARMS}
    results: dict[str, list[QuestionResult]] = {arm: [] for arm in ARMS}
    stamp = f"{container.clock.now():%Y%m%dT%H%M%SZ}"
    stopped: str | None = None
    for index, question in enumerate(dev_questions(set())):
        # Ranked here only to fill the report; DEPTH is what the other dev runs save.
        await container.pipeline.retriever.search(question.question, DEPTH)
        try:
            found = await _question(container, arms, question, ORDERS[index % len(ORDERS)])
        except BudgetExceededError as exc:
            stopped = str(exc)
            break
        for arm, result in found.items():
            results[arm].append(result)
            # One line per answer as soon as it is done, so that a stop loses nothing.
            line = REPORTS_DIR / f"dev-latency-{arm}-{stamp}.jsonl"
            with line.open("a", encoding="utf-8") as out:
                out.write(result.model_dump_json() + "\n")
        logger.info("%s done, %.4f USD so far", question.id, container.meter.run.cost_usd)
    return [_save(container, settings, arm, results[arm], stopped) for arm in ARMS]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="a saved dev v2 report")
    parser.add_argument("--run", action="store_true", help="really call the providers")
    parser.add_argument("--max-usd", type=float, help="cap of this invocation, with --run")
    parser.add_argument("--session-cap-usd", type=float, default=SESSION_CAP_USD)
    parser.add_argument("--allow-peak", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = shipping_settings(profile="shipping_v2")
    settings = settings.model_copy(update={"max_session_usd": args.session_cap_usd})
    found = estimate(args.reference, settings.usage_ledger_file, len(dev_questions(set())))
    logger.info("%s\nsession cap: %.2f USD", found.describe(), args.session_cap_usd)
    if not args.run:
        logger.info("Not run. Start it with --run once the estimate is accepted.")
        return
    if args.max_usd is None:
        raise SystemExit("--run needs --max-usd")
    if found.session_spent_usd + found.generation_usd > args.session_cap_usd:
        raise SystemExit("the estimate is over the session cap; nothing was called")
    for path in asyncio.run(run(settings, args.max_usd, allow_peak=args.allow_peak)):
        logger.info("saved %s", path.name)


if __name__ == "__main__":
    main()
