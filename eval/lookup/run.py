"""Measure the retrieval flags on the lookup questions: ranking only, no answer and no judge.

From apps/api: PYTHONPATH=.:../.. uv run python -m eval.lookup.run
"""

import argparse
import asyncio
import logging
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from adapters.cached_reranker import CachedReranker
from app.composition import Container, build_container
from app.config import Settings
from app.providers import build_embedder
from eval.lookup.articles import REPO
from eval.lookup.budget import lookup_caps, lookup_settings
from eval.lookup.generate import SEED, LookupQuestion, load_questions
from eval.lookup.report import ClauseHits, LookupReport, render
from eval.metrics.retrieval import Ranking, summarize
from eval.runners.retrieval_flags import Plan, Question, measure
from eval.runners.retrieval_flags_report import KS, StepLatency, Variant
from ports.embedder import Embedder
from retrieval.search import RetrievedArticle

logger = logging.getLogger("eval.lookup.run")

REPORTS_DIR = REPO / "eval/reports"
RERANK_CACHE = REPO / "data/cache/rerank-scores.jsonl"
# The first one is the baseline. dense+rerank comes first among the reranked ones.
VARIANTS = (
    Variant(name="dense"),
    Variant(name="dense+explicit", explicit=True),
    Variant(name="hybrid", hybrid=True),
    Variant(name="hybrid+explicit", hybrid=True, explicit=True),
    Variant(name="dense+rerank", rerank=True),
    Variant(name="hybrid+rerank", hybrid=True, rerank=True),
    Variant(name="hybrid(folded)+rerank", hybrid=True, rerank=True, tokenizer="bigram_folded"),
)


@dataclass(frozen=True)
class _Asked:
    row: LookupQuestion

    @property
    def id(self) -> str:
        return self.row.id

    @property
    def group(self) -> str:
        return self.row.type

    @property
    def question(self) -> str:
        return self.row.question

    @property
    def expected(self) -> list[int]:
        return [self.row.article]

    @property
    def core(self) -> list[int]:
        return []


def clause_found(row: LookupQuestion, found: Sequence[RetrievedArticle], k: int) -> bool:
    """Whether the text of the named clause is among the chunks of the top k articles. An
    article that is not split is one chunk holding all its clauses."""
    return any(
        chunk.clause_no in (row.clause, None)
        for article in found[:k]
        if article.article_no == row.article
        for chunk in article.chunks
    )


async def measure_lookup(
    container: Container,
    settings: Settings,
    rows: Sequence[LookupQuestion],
    query_embedder: Embedder,
) -> LookupReport:
    by_id = {row.id: row for row in rows}
    split = {c.article_no for c in container.catalog.chunks if c.clause_no}
    hits: defaultdict[tuple[str, int], list[tuple[bool, bool]]] = defaultdict(list)

    def observe(variant: Variant, asked: Question, found: list[RetrievedArticle]) -> None:
        row = by_id[asked.id]
        if row.clause:
            for k in KS:
                hits[variant.name, k].append((clause_found(row, found, k), row.article in split))

    flags = await measure(
        container,
        settings,
        [_Asked(row) for row in rows],
        query_embedder,
        Plan(VARIANTS, observe),
    )
    kinds = {
        config.variant.name: summarize(
            [Ranking(**{**r.model_dump(), "group": by_id[r.id].kind}) for r in config.rankings], KS
        )
        for config in flags.configs
    }
    return LookupReport(
        seed=SEED,
        flags=flags,
        kinds=kinds,
        clauses=[ClauseHits.of(name, k, found) for (name, k), found in hits.items()],
        article_of={row.id: row.article for row in rows},
    )


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = lookup_settings()
    container = build_container(settings, lookup_caps(settings))
    reranker = CachedReranker(container.reranker, RERANK_CACHE)
    container = replace(container, reranker=reranker)
    uncached = settings.model_copy(update={"embedding_cache_dir": None})
    query_embedder = build_embedder(uncached, container.meter)
    report = asyncio.run(measure_lookup(container, settings, load_questions(), query_embedder))
    if reranker.seconds:
        report.rerank_calls = StepLatency.of("rerank", reranker.seconds)
    stem = REPORTS_DIR / f"lookup-retrieval-{report.flags.started_at:%Y%m%dT%H%M%SZ}"
    _write(stem.with_suffix(".json"), report.model_dump_json() + "\n")
    _write(stem.with_suffix(".md"), render(report))
    logger.info("cost %.6f USD; report: %s.md", report.flags.cost_usd, stem)


def _write(path: Path, text: str) -> None:
    # "x": an earlier report is never overwritten.
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)


if __name__ == "__main__":
    main()
