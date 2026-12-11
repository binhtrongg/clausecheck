"""Measure the retrieval flags on the dev questions: ranking only, no answer and no judge.

Every call to a provider is an embedding or a rerank, under one session cap. The frozen test
split is never read. From apps/api:
    PYTHONPATH=.:../.. uv run python -m eval.runners.retrieval_flags
"""

import argparse
import asyncio
import logging
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from adapters.providers.usage import Caps
from app.composition import Container, build_container
from app.composition.retrieval import RetrievalParts, build_retriever, build_sparse_index
from app.config import Settings
from app.providers import build_embedder
from eval.metrics.retrieval import Ranking, summarize
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.dev_run import EVAL_DIR, git_commit
from eval.runners.retrieval_flags_report import (
    KS,
    ConfigResult,
    FlagsReport,
    StepLatency,
    Variant,
    render,
)
from ingestion.index.law_index import index_law
from ports.embedder import Embedder
from ports.reranker import Reranker, RerankResult
from ports.sparse_index import SparseIndex
from ports.types import Scored
from retrieval.catalog import LawChunk
from retrieval.explicit import named_articles
from retrieval.search import DenseRetriever, article_numbers

logger = logging.getLogger("eval.retrieval_flags")

BUDGET_USD = 0.10
LEDGER = EVAL_DIR.parent / "data/cache/usage-retrieval-flags.json"

# The first one is the baseline the others are compared with.
VARIANTS = (
    Variant(name="dense"),
    Variant(name="dense+explicit", explicit=True),
    Variant(name="hybrid", hybrid=True),
    Variant(name="hybrid+explicit", hybrid=True, explicit=True),
    Variant(name="hybrid+rerank", hybrid=True, rerank=True),
    Variant(name="hybrid+rerank+explicit", hybrid=True, rerank=True, explicit=True),
    # For reference: what each part of the above contributes.
    Variant(name="dense+rerank", rerank=True),
    Variant(name="hybrid(syllable)", hybrid=True, tokenizer="syllable"),
    Variant(name="hybrid(folded)", hybrid=True, tokenizer="bigram_folded"),
    Variant(name="hybrid(folded)+rerank", hybrid=True, rerank=True, tokenizer="bigram_folded"),
)


@dataclass
class _Clock:
    """Seconds spent in each step of one configuration."""

    steps: dict[str, list[float]] = field(default_factory=dict)
    reranked: int = 0

    def add(self, step: str, since: float) -> None:
        self.steps.setdefault(step, []).append(time.perf_counter() - since)


class _MemoEmbedder:
    """One real call per query, timed, so that every configuration searches the same vector."""

    def __init__(self, inner: Embedder) -> None:
        self._inner = inner
        self.model_id = inner.model_id
        self.dim = inner.dim
        self.vectors: dict[str, list[float]] = {}
        self.seconds: dict[str, float] = {}

    async def embed_query(self, text: str) -> list[float]:
        if text not in self.vectors:
            since = time.perf_counter()
            self.vectors[text] = await self._inner.embed_query(text)
            self.seconds[text] = time.perf_counter() - since
        return self.vectors[text]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return await self._inner.embed_documents(texts)


class _TimedDense(DenseRetriever):
    clock: _Clock

    async def hits(self, question: str, limit: int) -> list[tuple[float, LawChunk]]:
        since = time.perf_counter()
        found = await super().hits(question, limit)
        self.clock.add("vector", since)
        return found


class _TimedSparse:
    def __init__(self, inner: SparseIndex, clock: _Clock) -> None:
        self._inner = inner
        self._clock = clock

    async def add(self, docs: Mapping[str, str]) -> None:
        await self._inner.add(docs)

    async def search(self, query: str, top_k: int) -> list[Scored]:
        since = time.perf_counter()
        found = await self._inner.search(query, top_k)
        self._clock.add("bm25", since)
        return found


class _TimedReranker:
    def __init__(self, inner: Reranker, clock: _Clock) -> None:
        self._inner = inner
        self._clock = clock
        self.model_id = inner.model_id

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        since = time.perf_counter()
        found = await self._inner.rerank(query, docs, top_n)
        self._clock.add("rerank", since)
        self._clock.reranked += 1
        return found


async def _measure_variant(
    container: Container,
    settings: Settings,
    questions: Sequence[DevQuestion],
    embedder: _MemoEmbedder,
    variant: Variant,
) -> ConfigResult:
    chosen = settings.model_copy(update=variant.settings())
    clock = _Clock()
    dense = _TimedDense(
        embedder,
        container.vector_store,
        container.catalog,
        collection=container.collection,
        law_id=chosen.law_id,
    )
    dense.clock = clock
    parts = RetrievalParts(
        dense,
        _TimedSparse(build_sparse_index(chosen, container.catalog), clock),
        container.catalog,
        _TimedReranker(container.reranker, clock),
    )
    retriever = build_retriever(chosen, parts)
    used = container.meter.run
    requests, cost, neurons = used.requests, used.cost_usd, used.neurons
    rankings = []
    for q in questions:
        since = time.perf_counter()
        found = await retriever.search(q.question, max(KS))
        clock.add("retrieval", since)
        clock.steps.setdefault("total", []).append(
            clock.steps["retrieval"][-1] + embedder.seconds[q.question]
        )
        rankings.append(
            Ranking(
                id=q.id,
                group=q.group,
                expected=q.expected,
                core=q.core,
                ranked=article_numbers(found),
            )
        )
    return ConfigResult(
        variant=variant,
        summary=summarize(rankings, KS),
        rankings=rankings,
        latency=[StepLatency.of(step, seconds) for step, seconds in clock.steps.items()],
        rerank_fallbacks=len(questions) - clock.reranked if variant.rerank else 0,
        api_requests=used.requests - requests,
        cost_usd=used.cost_usd - cost,
        neurons=used.neurons - neurons,
    )


async def measure(
    container: Container,
    settings: Settings,
    questions: Sequence[DevQuestion],
    query_embedder: Embedder,
    variants: Sequence[Variant] = VARIANTS,
) -> FlagsReport:
    """`query_embedder` must not cache, or the embedding latency would be the cache's."""
    await index_law(
        container.catalog,
        container.embedder,
        container.vector_store,
        collection=container.collection,
        law_id=settings.law_id,
    )
    indexing_requests = container.meter.run.requests
    embedder = _MemoEmbedder(query_embedder)
    for q in questions:
        await embedder.embed_query(q.question)
    query_requests = container.meter.run.requests - indexing_requests
    results = [
        await _measure_variant(container, settings, questions, embedder, v) for v in variants
    ]
    used = container.meter.run
    return FlagsReport(
        started_at=container.clock.now(),
        git_commit=git_commit(),
        embedder=embedder.model_id,
        reranker=container.reranker.model_id,
        rerank_candidates=settings.rerank_candidates,
        rerank_timeout_s=settings.rerank_timeout_s,
        hybrid_candidates=settings.hybrid_candidates,
        rrf_k=settings.rrf_k,
        top_k=settings.top_k,
        naming_an_article=[q.id for q in questions if named_articles(q.question)],
        indexing_requests=indexing_requests,
        query_embed_requests=query_requests,
        embed_latency=StepLatency.of("embed", list(embedder.seconds.values())),
        cost_usd=used.cost_usd,
        session_usd=container.meter.session_usd,
        neurons=used.neurons,
        configs=results,
    )


def _settings() -> Settings:
    # Given here so that no environment can point this run at a model that answers, or at the
    # running Qdrant.
    return Settings(
        profile="default",
        generator_provider="fake",
        ocr_provider="fake",
        embedder_provider="cloudflare",
        reranker_provider="cloudflare",
        vector_store="memory",
        storage="memory",
        max_run_usd=BUDGET_USD,
        max_session_usd=BUDGET_USD,
        usage_ledger_file=LEDGER,
    )


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = _settings()
    caps = Caps(BUDGET_USD, BUDGET_USD, settings.max_daily_neurons)
    container = build_container(settings, caps)
    uncached = settings.model_copy(update={"embedding_cache_dir": None})
    query_embedder = build_embedder(uncached, container.meter)
    questions = load_dev(EVAL_DIR / "golden")
    report = asyncio.run(measure(container, settings, questions, query_embedder))
    stem = f"dev-retrieval-flags-{report.started_at:%Y%m%dT%H%M%SZ}"
    path = EVAL_DIR / "reports" / stem
    # "x": an earlier report is never overwritten.
    _write(path.with_suffix(".json"), report.model_dump_json(indent=2) + "\n")
    _write(path.with_suffix(".md"), render(report))
    logger.info("cost %.6f USD, %.1f neurons; report: %s.md", report.cost_usd, report.neurons, path)


def _write(path: Path, text: str) -> None:
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)


if __name__ == "__main__":
    main()
