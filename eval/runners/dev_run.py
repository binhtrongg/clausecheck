"""Run the dev questions: article recall@k and, unless --retrieval-only, cited answers.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.dev_run
"""

import argparse
import asyncio
import logging
import subprocess
from pathlib import Path

from adapters.cached_embedder import CachedEmbedder
from adapters.fakes.event_sink import RecordingEventSink
from agent.answer import Answer
from agent.prompts import PROMPT_VERSION, SYSTEM_PROMPT, user_prompt
from agent.rewrite import REWRITE_PROMPT_VERSION
from app.composition import Container, build_container
from app.config import Settings
from app.providers import deepseek_price
from eval.metrics.retrieval import Ranking, misses, summarize
from eval.runners import budget
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.delivery import add_delivery_argument, answer_text, streaming_for
from eval.runners.report import AnswerRecord, QuestionResult, Report, RunConfig, Usage
from events.emitter import RunEmitter
from ingestion.index.law_index import index_law
from ports.errors import BudgetExceededError, PortError

logger = logging.getLogger("eval.dev_run")

EVAL_DIR = Path(__file__).resolve().parents[1]
RECALL_KS = (1, 3, 5, 10, 20, 50)
REWRITE_CACHE_DIR = EVAL_DIR.parent / "data/cache/rewrites"


def _check_embeddings(
    container: Container, settings: Settings, questions: list[DevQuestion]
) -> float:
    """Refuse before spending if what is not cached would break a cap; return its price."""
    texts = [chunk.text for chunk in container.catalog.chunks]
    texts += [q.question for q in questions]
    if isinstance(container.embedder, CachedEmbedder):
        texts = container.embedder.missing(texts)
    tokens = budget.estimate_tokens(sum(map(len, texts)))
    usd = tokens * settings.embedder_usd_per_mtok / budget.PER_MILLION
    neurons = tokens * settings.embedder_neurons_per_mtok / budget.PER_MILLION
    container.meter.check(usd=usd, neurons=neurons)
    return usd


async def _retrieve(
    container: Container, questions: list[DevQuestion], settings: Settings
) -> tuple[list[QuestionResult], int]:
    """Rank articles for every question; also return the total size of the answer prompts."""
    results: list[QuestionResult] = []
    prompt_chars = 0
    depth = max(*RECALL_KS, settings.top_k)
    rewriter = container.pipeline.rewriter
    for q in questions:
        rewrite = await rewriter.rewrite(q.question) if rewriter else None
        query = rewriter.search_query(rewrite) if rewriter and rewrite else q.question
        found = await container.pipeline.retriever.search(query, depth)
        context = user_prompt(q.question, found[: settings.top_k])
        prompt_chars += len(SYSTEM_PROMPT) + len(context)
        results.append(
            QuestionResult(
                id=q.id,
                group=q.group,
                expected=q.expected,
                core=q.core,
                ranked=[article.article_no for article in found],
                label_verified=q.label_verified,
                question=q.question,
                rewritten=rewrite.rewritten if rewrite else None,
                removed_numbers=rewrite.removed_numbers if rewrite else [],
            )
        )
    return results, prompt_chars


def _record(question: DevQuestion, answer: Answer, text: str) -> AnswerRecord:
    return AnswerRecord(
        id=question.id,
        text=text,
        streamed=answer.streamed,
        citations=[
            f"Điều {c.article_no}" + (f" khoản {c.clause_no}" if c.clause_no else "")
            for c in answer.citations
        ],
        ungrounded=list(answer.ungrounded),
        rejected_text=answer.rejected_text,
        llm_calls=answer.llm_calls,
        input_tokens=answer.usage.input_tokens,
        output_tokens=answer.usage.output_tokens,
        attachment_ignored=question.has_attachment,
    )


async def answer_all(
    container: Container, questions: list[DevQuestion], results: list[QuestionResult]
) -> str | None:
    """Fill in answers; return why the run stopped early, if it did."""
    for question, result in zip(questions, results, strict=True):
        sink = RecordingEventSink()
        emitter = RunEmitter(sink, container.clock, run_id=question.id)
        try:
            answer = await container.pipeline.run(question.question, emitter)
        except BudgetExceededError as exc:
            return str(exc)
        except PortError as exc:
            logger.error("%s: %s", question.id, exc)
            result.error = str(exc)
            continue
        result.answer = _record(question, answer, answer_text(answer, sink))
    return None


def git_commit() -> str:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout

    dirty = "-dirty" if git("status", "--porcelain").strip() else ""
    return git("rev-parse", "--short", "HEAD").strip() + dirty


def _mode(settings: Settings) -> str:
    return "hybrid" if settings.hybrid_search else settings.retrieval_mode


def _config(container: Container, settings: Settings) -> RunConfig:
    return RunConfig(
        embedder_provider=settings.embedder_provider,
        embedder_id=container.embedder.model_id,
        embedder_dim=container.embedder.dim,
        generator_provider=settings.generator_provider,
        generator_model=container.llm.model_id,
        reranker=container.reranker.model_id if settings.rerank else "none",
        rerank_candidates=settings.rerank_candidates if settings.rerank else None,
        explicit_article_lookup=settings.explicit_article_lookup,
        vector_store=settings.vector_store,
        top_k=settings.top_k,
        retrieval_mode=_mode(settings),
        sparse_tokenizer=settings.sparse_tokenizer if _mode(settings) != "dense" else None,
        rrf_k=settings.rrf_k if settings.hybrid_search else None,
        rewrite_mode=settings.rewrite_mode,
        rewrite_prompt_version=(REWRITE_PROMPT_VERSION if settings.rewrite_mode != "off" else None),
        chunking="article, long articles split by clause",
        prompt_version=PROMPT_VERSION,
        streaming=settings.streaming,
        git_commit=git_commit(),
    )


async def run(settings: Settings, *, retrieval_only: bool) -> Report:
    container = build_container(settings)
    started_at = container.clock.now()
    config = _config(container, settings)
    questions = load_dev(EVAL_DIR / "golden")

    estimate = _check_embeddings(container, settings, questions)
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    results, prompt_chars = await _retrieve(container, questions, settings)

    stopped = None
    if not retrieval_only:
        # Peak prices, so the estimate holds whatever time the run happens.
        price = deepseek_price(settings)
        estimate += len(questions) * budget.llm_estimate(
            prompt_chars // len(questions),
            settings.generator_max_output_tokens,
            price,
        )
        logger.info("estimated cost of this run (worst case): %.4f USD", estimate)
        container.meter.check(usd=estimate)
        stopped = await answer_all(container, questions, results)

    rankings = [Ranking.model_validate(r.model_dump()) for r in results]
    used = container.meter.run
    return Report(
        started_at=started_at,
        config=config,
        usage=Usage(
            estimated_usd=estimate,
            cost_usd=used.cost_usd,
            session_usd=container.meter.session_usd,
            requests=used.requests,
            input_tokens=used.input_tokens,
            output_tokens=used.output_tokens,
            neurons=used.neurons,
            neurons_today=container.meter.neurons_today(),
        ),
        stopped_early=stopped,
        summary=summarize(rankings, RECALL_KS),
        misses=misses(rankings, settings.top_k),
        results=results,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrieval-only", action="store_true")
    add_delivery_argument(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = Settings(rewrite_cache_dir=REWRITE_CACHE_DIR, streaming=streaming_for(args))
    if "fake" in (settings.embedder_provider, settings.generator_provider):
        raise SystemExit("refusing to measure fake adapters: set the real providers")

    report = asyncio.run(run(settings, retrieval_only=args.retrieval_only))
    kind = "retrieval" if args.retrieval_only else "answers"
    if settings.rewrite_mode != "off":
        kind = f"{kind}-{settings.rewrite_mode}"
    if _mode(settings) != "dense":
        kind = f"{kind}-{_mode(settings)}-{settings.sparse_tokenizer}"
    path = EVAL_DIR / "reports" / f"dev-{kind}-{report.started_at:%Y%m%dT%H%M%SZ}.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    for score in report.summary:
        recall = (
            " ".join(f"@{k}={v:.3f}/{score.core_recall[k]:.3f}" for k, v in score.recall.items())
            or "n/a"
        )
        logger.info(
            "%s (%d/%d scored, full/core): %s", score.group, score.scored, score.questions, recall
        )
    for miss in report.misses:
        logger.info("miss %s: %s not in %s", miss.id, miss.missing, miss.ranked)
    used = report.usage
    logger.info("cost %.6f USD, %.1f neurons; report: %s", used.cost_usd, used.neurons, path)


if __name__ == "__main__":
    main()
