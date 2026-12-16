"""Answer the scored dev questions with agentic variants and their controls.

A variant is a planner prompt and a tool-call limit. Each variant `X` may be paired with `X_n`,
dense retrieval with as many articles, which separates what agentic search finds from the effect
of a longer context. From apps/api (PYTHONPATH=.:../..):
    uv run python -m eval.runners.agentic_run --run 1 --variant plan-v0 --variant plan-v2:3
"""

import argparse
import asyncio
import logging
import time
from dataclasses import dataclass, replace

from agent.agentic import AgenticSearch, SearchOutcome
from agent.answer import Answer, AnswerPipeline
from agent.context import RunContext
from agent.timings import StageTimings
from app.composition import Container, build_agent, build_container
from app.config import Settings
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.delivery import (
    TimedSink,
    add_delivery_argument,
    answer_text,
    step_kinds,
    streaming_for,
)
from eval.runners.dev_run import EVAL_DIR, _config, _record
from eval.runners.report import (
    QuestionResult,
    Report,
    SearchRecord,
    ToolCallRecord,
    ToolTrace,
    Usage,
)
from events.emitter import RunEmitter
from ingestion.index.law_index import index_law
from ports.errors import BudgetExceededError, PortError

logger = logging.getLogger("eval.agentic_run")

# Depth of the dense ranking saved for recall@k.
DEPTH = 50
# A reply cut at the output limit is asked for again, at most this many times in all.
ATTEMPTS = 3
DEFAULT_LIMIT = 3


@dataclass(frozen=True)
class Variant:
    prompt: str
    max_tool_calls: int

    @property
    def name(self) -> str:
        if self.max_tool_calls == DEFAULT_LIMIT:
            return self.prompt
        return f"{self.prompt}-cap{self.max_tool_calls}"

    def settings(self, base: Settings) -> Settings:
        values = {
            **base.model_dump(),
            "agentic": True,
            "agent_prompt_version": self.prompt,
            "max_search_calls": self.max_tool_calls,
        }
        return Settings.model_validate(values)


def _search_record(outcome: SearchOutcome) -> SearchRecord:
    return SearchRecord(
        tool_calls=[
            ToolCallRecord(name=c.name, argument=c.argument, articles=list(c.articles))
            for c in outcome.tool_calls
        ],
        planner_calls=outcome.planner_calls,
        input_tokens=outcome.input_tokens,
        output_tokens=outcome.output_tokens,
        stop_reason=outcome.stop_reason,
        used_fallback=outcome.used_fallback,
        search_limit_reached=outcome.search_limit_reached,
    )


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


async def answer_question(
    container: Container,
    pipeline: AnswerPipeline,
    question: DevQuestion,
    result: QuestionResult,
    context: RunContext | None = None,
) -> Answer | None:
    """Run one question, filling in `result` with the answer and what it cost."""
    for attempt in range(1, ATTEMPTS + 1):
        sink = TimedSink()
        emitter = RunEmitter(sink, container.clock, run_id=question.id)
        cost_before = container.meter.run.cost_usd
        started = time.monotonic()
        # Fresh for each attempt, and counted from here like `seconds`.
        timed = replace(context or RunContext(), timings=StageTimings())
        try:
            answer = await pipeline.run(question.question, emitter, context=timed)
            break
        except BudgetExceededError:
            raise
        except PortError as exc:
            logger.error("%s attempt %d: %s", question.id, attempt, exc)
            result.error = str(exc)
    else:
        return None
    result.error = None
    record = _record(question, answer, answer_text(answer, sink))
    record.attempts = attempt
    record.seconds = round(time.monotonic() - started, 2)
    record.cost_usd = container.meter.run.cost_usd - cost_before
    record.context = [a.article_no for a in answer.retrieved]
    record.context_chars = sum(len(c.text) for a in answer.retrieved for c in a.chunks)
    record.search = _search_record(answer.search) if answer.search else None
    record.steps = step_kinds(sink)
    record.tool_traces = [
        ToolTrace(
            kind=f"step:{kind}",
            start_ms=int((began - started) * 1000),
            duration_ms=int((ended - began) * 1000),
        )
        for kind, began, ended in sink.steps
    ]
    record.amendment_ids = list(answer.amendment_ids)
    record.timings = timed.timings.report()
    if sink.first_text_at is not None:
        record.first_text_seconds = round(sink.first_text_at - started, 2)
    record.attachment_ignored = question.has_attachment and not (context and context.attachments)
    result.answer = record
    return answer


@dataclass(frozen=True)
class _Setup:
    container: Container
    settings: Settings
    agentic: dict[str, AnswerPipeline]
    variants: tuple[Variant, ...]
    same_size: bool
    plain: bool


def _build(settings: Settings, args: argparse.Namespace) -> _Setup:
    variants = []
    for text in args.variant:
        prompt, _, limit = text.partition(":")
        variants.append(Variant(prompt, int(limit or DEFAULT_LIMIT)))
    # One container for every pipeline: two usage meters would overwrite each other's ledger.
    container = build_container(settings)
    retriever = container.pipeline.retriever
    pipelines = {
        v.name: AnswerPipeline(
            retriever,
            container.llm,
            top_k=settings.top_k,
            agent=build_agent(v.settings(settings), container.llm, retriever, container.catalog),
            stream=settings.streaming,
        )
        for v in variants
    }
    return _Setup(
        container, settings, pipelines, tuple(variants), not args.no_same_size, args.dense
    )


async def _question(
    setup: _Setup, question: DevQuestion, ranked: list[int]
) -> dict[str, QuestionResult]:
    """All conditions back to back, so that provider drift hits them alike."""
    container = setup.container
    results: dict[str, QuestionResult] = {}
    if setup.plain:
        results["dense"] = _result(question, ranked)
        await answer_question(container, container.pipeline, question, results["dense"])
    for name, pipeline in setup.agentic.items():
        results[name] = _result(question, ranked)
        found = await answer_question(container, pipeline, question, results[name])
        if found is not None:
            results[name].ranked = [a.article_no for a in found.retrieved]
        if not setup.same_size:
            continue
        same = results[f"{name}_n"] = _result(question, ranked)
        if found is None:
            same.error = "no agentic answer to match"
            continue
        size = max(len(found.retrieved), 1)
        matched = AnswerPipeline(
            container.pipeline.retriever, container.llm, top_k=size, stream=setup.settings.streaming
        )
        await answer_question(container, matched, question, same)
    return results


def _report(setup: _Setup, name: str, results: list[QuestionResult]) -> Report:
    config = _config(setup.container, setup.settings)
    for variant in setup.variants:
        agent = setup.agentic[variant.name].agent
        if name == variant.name and isinstance(agent, AgenticSearch):
            config.agent = f"{agent.prompt_version}, {agent.limits}"
        if name == f"{variant.name}_n":
            config.chunking += f"; top_k = article count of the {variant.name} answer"
    answers = [r.answer for r in results if r.answer]
    meter = setup.container.meter
    # Cost and tokens are this condition's; neurons and session cost are the process so far.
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
        started_at=setup.container.clock.now(),
        config=config,
        usage=usage,
        stopped_early=None,
        summary=[],
        misses=[],
        results=results,
    )


async def run(setup: _Setup, number: int) -> None:
    container = setup.container
    questions = [q for q in load_dev(EVAL_DIR / "golden") if q.expected]
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=setup.settings.law_id,
    )
    collected: dict[str, list[QuestionResult]] = {}
    for question in questions:
        found = await container.pipeline.retriever.search(question.question, DEPTH)
        results = await _question(setup, question, [a.article_no for a in found])
        for name, result in results.items():
            collected.setdefault(name, []).append(result)
        logger.info("run %d %s done", number, question.id)
    for name, results_of in collected.items():
        report = _report(setup, name, results_of)
        stamp = f"{report.started_at:%Y%m%dT%H%M%SZ}"
        path = EVAL_DIR / "reports" / f"dev-agentic-{name}-run{number}-{stamp}.json"
        path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
        logger.info("saved %s, %.4f USD", path.name, report.usage.cost_usd)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--variant", action="append", required=True, help="prompt[:max_calls]")
    parser.add_argument("--dense", action="store_true", help="also run plain dense")
    parser.add_argument("--no-same-size", action="store_true")
    add_delivery_argument(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = Settings(streaming=streaming_for(args))
    if "fake" in (settings.embedder_provider, settings.generator_provider):
        raise SystemExit("refusing to measure fake adapters: set the real providers")
    asyncio.run(run(_build(settings, args), args.run))


if __name__ == "__main__":
    main()
