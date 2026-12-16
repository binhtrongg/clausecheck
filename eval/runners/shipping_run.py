"""Answer the dev questions on the shipping profile, to be graded later without generating again.

By default this only PRINTS what the run would cost and stops. Nothing is called until the owner
has seen the estimate and the run is started with --run. From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.shipping_run            # estimate only
    uv run python -m eval.runners.shipping_run --run      # after the owner's go-ahead
Grade the saved report with `eval.runners.shipping_score`, which does not generate again.

The system message and the planner's first message are the same for every question, so a
provider that caches the start of a prompt can reuse it: do not put anything that varies there.
"""

import argparse
import asyncio
import logging
import re
from pathlib import Path
from typing import Literal

from adapters.providers.usage import Caps
from agent.attachments import AttachmentText
from agent.context import RunContext
from app.composition import Container, build_container
from app.config import Settings
from eval.runners.agentic_run import DEPTH, answer_question
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.dev_run import EVAL_DIR, _config
from eval.runners.report import QuestionResult, Report, TokenCheck, Usage
from eval.runners.shipping_estimate import HARD_CAP_USD, describe, estimate
from eval.runners.tracing import Traced, traced
from ingestion.index.law_index import index_law
from ports.vision_ocr import PageText

logger = logging.getLogger("eval.shipping_run")

REPORTS_DIR = EVAL_DIR / "reports"
GOLDEN_DIR = EVAL_DIR / "golden"
# The cumulative session ledger (data/cache/usage.json) holds ~2.38 USD after the
# 2026-12-09..15 dev and v1 frozen-test runs; raised from 2.6 so the 46-question
# heldout_v2 run (HARD_CAP_USD = 0.40) is not blocked by prior spend.
SESSION_CAP_USD = 3.0
DEEPSEEK_LOGGER = "adapters.providers.deepseek"
TOKEN_LINE = re.compile(
    r"estimated (?P<ei>\d+) in, (?P<eo>\d+) out; counted (?P<ci>\d+) in, (?P<co>\d+) out"
)


class _TokenLines(logging.Handler):
    """Collects the numbers the streaming adapter logs; it never sees any text."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.checks: list[TokenCheck] = []

    def emit(self, record: logging.LogRecord) -> None:
        found = TOKEN_LINE.search(record.getMessage())
        if found:
            self.checks.append(
                TokenCheck(
                    estimated_input=int(found["ei"]),
                    estimated_output=int(found["eo"]),
                    counted_input=int(found["ci"]),
                    counted_output=int(found["co"]),
                )
            )


ShippingProfile = Literal["shipping", "shipping_v2"]
# Only "shipping" has a measurement on the test split.
UNMEASURED = " (chưa đo trên test)"


def shipping_settings(
    planner: bool = False,
    tool_reasoning: Literal["default", "none", "low"] = "default",
    profile: ShippingProfile = "shipping",
) -> Settings:
    newer = profile == "shipping_v2"
    # Memory store: the index is rebuilt from the cached embeddings, the server's is not touched.
    settings = Settings(
        profile=profile,
        # Given outright, so that a .env cannot add them to the measured configuration.
        persona_dam=newer,
        offtopic_skip=newer,
        followup_context=newer,
        # The server's call that names conversations must not be made, or billed, by a measurement.
        auto_title=False,
        vector_store="memory",
        max_session_usd=SESSION_CAP_USD,
        planner=planner,
        tool_step_reasoning=tool_reasoning,
    )
    if "fake" in (settings.embedder_provider, settings.generator_provider):
        raise SystemExit("refusing to measure fake adapters: set the real providers")
    return settings


def dev_questions(groups: set[str]) -> list[DevQuestion]:
    """Every dev question, answered or not by a label, except the groups left out."""
    return [q for q in load_dev(GOLDEN_DIR) if q.group not in groups]


def _context_of(question: DevQuestion, golden_dir: Path = GOLDEN_DIR) -> RunContext | None:
    """The attachment text as the chat would hand it over (one page per file)."""
    if not question.attachments:
        return None
    texts = tuple(
        AttachmentText(number, (PageText(1, (golden_dir / name).read_text(encoding="utf-8")),))
        for number, name in enumerate(question.attachments, start=1)
    )
    return RunContext(attachments=texts)


def _result(question: DevQuestion, ranked: list[int]) -> QuestionResult:
    return QuestionResult(
        id=question.id,
        group=question.group,
        expected=question.expected,
        core=question.core,
        ranked=ranked,
        label_verified=question.label_verified,
        question=question.question,
    )


async def one_question(
    container: Container,
    run_with: Traced,
    question: DevQuestion,
    golden_dir: Path = GOLDEN_DIR,
) -> QuestionResult:
    found = await container.pipeline.retriever.search(question.question, DEPTH)
    result = _result(question, [a.article_no for a in found])
    tokens = _TokenLines()
    watched = logging.getLogger(DEEPSEEK_LOGGER)
    watched.addHandler(tokens)
    try:
        with run_with.tracer.recording():
            await answer_question(
                container, run_with.pipeline, question, result, _context_of(question, golden_dir)
            )
    finally:
        watched.removeHandler(tokens)
    if result.answer:
        result.answer.token_checks = tokens.checks
        run_with.tracer.fill(result.answer)
    return result


async def run(
    settings: Settings,
    questions: list[DevQuestion],
    max_usd: float,
    tag: str,
    split: str = "dev",
    golden_dir: Path = GOLDEN_DIR,
) -> Report:
    caps = Caps(max_usd, settings.max_session_usd, settings.max_daily_neurons)
    container = build_container(settings, caps)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    stamp = f"{container.clock.now():%Y%m%dT%H%M%SZ}"
    lines = REPORTS_DIR / f"{split}-shipping-{tag}-{stamp}.jsonl"
    run_with = traced(container, settings)
    results: list[QuestionResult] = []
    for question in questions:
        results.append(await one_question(container, run_with, question, golden_dir))
        # One line per question as soon as it is done, so that a stop loses nothing.
        with lines.open("a", encoding="utf-8") as out:
            out.write(results[-1].model_dump_json() + "\n")
        logger.info("%s done, %.4f USD so far", question.id, container.meter.run.cost_usd)
    return build_report(container, settings, results, split)


def build_report(
    container: Container, settings: Settings, results: list[QuestionResult], split: str
) -> Report:
    config = _config(container, settings)
    config.split = split
    unmeasured = "" if split != "dev" or settings.profile == "shipping" else UNMEASURED
    config.agent = (
        f"{settings.profile} profile{unmeasured}, "
        f"planner={settings.planner}, "
        f"tool_step_reasoning={settings.tool_step_reasoning}: {settings.agent_prompt_version}"
    )
    answers = [r.answer for r in results if r.answer]
    meter = container.meter
    usage = Usage(
        estimated_usd=0,
        cost_usd=sum(a.cost_usd or 0 for a in answers),
        session_usd=meter.session_usd,
        requests=sum(a.llm_calls for a in answers),
        input_tokens=sum(a.input_tokens for a in answers),
        output_tokens=sum(a.output_tokens for a in answers),
        neurons=meter.run.neurons,
        neurons_today=meter.neurons_today(),
    )
    return Report(
        started_at=container.clock.now(),
        config=config,
        usage=usage,
        stopped_early=None,
        summary=[],
        misses=[],
        results=results,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="really call the providers")
    parser.add_argument("--max-usd", type=float, default=HARD_CAP_USD)
    parser.add_argument("--skip-group", action="append", default=[], help="e.g. C")
    parser.add_argument("--planner", action="store_true", help="the single-call planner on")
    parser.add_argument("--tool-reasoning", choices=["default", "none", "low"], default="default")
    parser.add_argument("--profile", choices=["shipping", "shipping_v2"], default="shipping")
    parser.add_argument("--tag", default="agentic", help="name part of the saved report")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = shipping_settings(args.planner, args.tool_reasoning, args.profile)
    questions = dev_questions(set(args.skip_group))
    found = estimate(
        len(questions),
        REPORTS_DIR,
        settings.usage_ledger_file,
        settings.max_session_usd,
        args.max_usd,
    )
    logger.info("%s", describe(found))
    if not args.run:
        logger.info("Not run. Start it with --run once the estimate is accepted.")
        return
    if not found.within_cap:
        raise SystemExit("the estimate is over the hard cap; nothing was called")
    tag = args.tag if args.profile == "shipping" else f"v2-{args.tag}"
    report = asyncio.run(run(settings, questions, found.cap_usd, tag))
    path = REPORTS_DIR / f"dev-shipping-{tag}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    logger.info("saved %s, %.4f USD", path.name, report.usage.cost_usd)


if __name__ == "__main__":
    main()
