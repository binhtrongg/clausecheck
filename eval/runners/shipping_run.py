"""Answer the dev questions on the shipping profile, to be graded later without generating again.

By default this only PRINTS what the run would cost and stops. Nothing is called until the owner
has seen the estimate and the run is started with --run. From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.shipping_run            # estimate only
    uv run python -m eval.runners.shipping_run --run      # after the owner's go-ahead

The system message and the planner's first message are the same for every question, so a
provider that caches the start of a prompt can reuse it: do not put anything that varies there.
"""

import argparse
import asyncio
import logging

from adapters.providers.usage import Caps
from app.composition import Container, build_container
from app.config import Settings
from eval.runners.agentic_run import DEPTH, answer_question
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.dev_run import EVAL_DIR, _config
from eval.runners.report import QuestionResult, Report, Usage
from eval.runners.shipping_estimate import HARD_CAP_USD, describe, estimate
from ingestion.index.law_index import index_law

logger = logging.getLogger("eval.shipping_run")

REPORTS_DIR = EVAL_DIR / "reports"


def shipping_settings() -> Settings:
    settings = Settings(profile="shipping")
    if "fake" in (settings.embedder_provider, settings.generator_provider):
        raise SystemExit("refusing to measure fake adapters: set the real providers")
    return settings


def dev_questions(groups: set[str]) -> list[DevQuestion]:
    questions = [q for q in load_dev(EVAL_DIR / "golden") if q.expected]
    return [q for q in questions if q.group not in groups]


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


async def run(settings: Settings, questions: list[DevQuestion], max_usd: float) -> Report:
    # The run cap applies to the whole process outside a chat run, so this is the hard stop.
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
    lines = REPORTS_DIR / f"dev-shipping-{stamp}.jsonl"
    results: list[QuestionResult] = []
    for question in questions:
        results.append(await _one(container, question))
        # One line per question as soon as it is done, so that a stop loses nothing.
        with lines.open("a", encoding="utf-8") as out:
            out.write(results[-1].model_dump_json() + "\n")
        logger.info("%s done, %.4f USD so far", question.id, container.meter.run.cost_usd)
    return _report(container, settings, results)


async def _one(container: Container, question: DevQuestion) -> QuestionResult:
    found = await container.pipeline.retriever.search(question.question, DEPTH)
    result = _result(question, [a.article_no for a in found])
    await answer_question(container, container.pipeline, question, result)
    return result


def _report(container: Container, settings: Settings, results: list[QuestionResult]) -> Report:
    config = _config(container, settings)
    config.agent = f"shipping profile: {settings.agent_prompt_version}, calc_tools"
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
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = shipping_settings()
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
    report = asyncio.run(run(settings, questions, found.cap_usd))
    path = REPORTS_DIR / f"dev-shipping-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    logger.info("saved %s, %.4f USD", path.name, report.usage.cost_usd)


if __name__ == "__main__":
    main()
