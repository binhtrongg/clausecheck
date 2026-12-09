"""Ablation: answer dev questions from their labelled articles instead of retrieved ones.

Separates retrieval errors from generation errors. The generator receives article text only.
From apps/api: PYTHONPATH=.:../.. uv run python -m eval.runners.oracle
"""

import argparse
import asyncio
import dataclasses
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic import BaseModel

from agent.answer import AnswerPipeline
from agent.prompts import PROMPT_VERSION
from app.composition import build_container
from app.config import Settings
from eval.runners.dataset import DevQuestion, load_dev
from eval.runners.delivery import add_delivery_argument, streaming_for
from eval.runners.dev_run import EVAL_DIR, answer_all, git_commit
from eval.runners.report import QuestionResult, Report, RunConfig, Usage
from retrieval.catalog import ChunkCatalog
from retrieval.search import RetrievedArticle

logger = logging.getLogger("eval.oracle")

RUNS = 2


class _ArticleRef(BaseModel):
    article: int


class _LabelId(BaseModel):
    id: str


class _LabelArticles(BaseModel):
    expected_articles: list[_ArticleRef]
    evidence: list[_ArticleRef] = []


def oracle_articles(labels_file: Path, ids: set[str]) -> dict[str, list[int]]:
    """Every article a label names, expected or quoted as evidence, in article order."""
    found: dict[str, list[int]] = {}
    for line in labels_file.read_text(encoding="utf-8").splitlines():
        if not line.strip() or (label_id := _LabelId.model_validate_json(line).id) not in ids:
            continue
        label = _LabelArticles.model_validate_json(line)
        numbers = {ref.article for ref in [*label.expected_articles, *label.evidence]}
        found[label_id] = sorted(numbers)
    return found


class OracleRetriever:
    """Returns the whole text of fixed articles for each known question; ignores top_k."""

    def __init__(
        self, catalog: ChunkCatalog, articles: Mapping[str, Sequence[int]], law_id: str
    ) -> None:
        self.law_id = law_id
        self._articles = articles
        self._catalog = catalog

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        found = []
        for number in self._articles[question]:
            chunks = tuple(
                c
                for c in self._catalog.chunks
                if c.law_id == self.law_id and c.article_no == number
            )
            if not chunks:
                raise ValueError(f"article {number} is not in the corpus")
            found.append(RetrievedArticle(article_no=number, score=1.0, chunks=chunks))
        return found


def _result(question: DevQuestion, articles: list[int]) -> QuestionResult:
    return QuestionResult(
        id=question.id,
        group=question.group,
        expected=question.expected,
        core=question.core,
        ranked=articles,
        label_verified=question.label_verified,
        question=question.question,
    )


async def run_once(settings: Settings) -> Report:
    container = build_container(settings)
    started_at = container.clock.now()
    questions = [q for q in load_dev(EVAL_DIR / "golden") if q.expected]
    articles = oracle_articles(EVAL_DIR / "golden/labels.jsonl", {q.id for q in questions})
    retriever = OracleRetriever(
        container.catalog, {q.question: articles[q.id] for q in questions}, settings.law_id
    )
    pipeline = AnswerPipeline(
        retriever, container.llm, top_k=settings.top_k, stream=settings.streaming
    )
    config = RunConfig(
        embedder_provider="none",
        embedder_id="oracle",
        embedder_dim=0,
        generator_provider=settings.generator_provider,
        generator_model=container.llm.model_id,
        reranker="none",
        vector_store="none",
        top_k=settings.top_k,
        chunking="oracle: whole labelled articles",
        prompt_version=PROMPT_VERSION,
        streaming=settings.streaming,
        git_commit=git_commit(),
    )
    results = [_result(q, articles[q.id]) for q in questions]
    stopped = await answer_all(
        dataclasses.replace(container, pipeline=pipeline), questions, results
    )
    used = container.meter.run
    return Report(
        started_at=started_at,
        config=config,
        usage=Usage(
            estimated_usd=used.cost_usd,
            cost_usd=used.cost_usd,
            session_usd=container.meter.session_usd,
            requests=used.requests,
            input_tokens=used.input_tokens,
            output_tokens=used.output_tokens,
            neurons=used.neurons,
            neurons_today=container.meter.neurons_today(),
        ),
        stopped_early=stopped,
        summary=[],
        misses=[],
        results=results,
    )


async def run_all(settings: Settings) -> None:
    for number in range(1, RUNS + 1):
        report = await run_once(settings)
        path = EVAL_DIR / "reports" / f"dev-oracle-{report.started_at:%Y%m%dT%H%M%SZ}.json"
        path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
        answered = sum(r.answer is not None for r in report.results)
        logger.info(
            "run %d: %d/%d answered, %.4f USD, %s; %s",
            number,
            answered,
            len(report.results),
            report.usage.cost_usd,
            report.stopped_early or "complete",
            path.name,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_delivery_argument(parser)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = Settings(streaming=streaming_for(args))
    if settings.generator_provider == "fake":
        raise SystemExit("refusing to measure a fake generator")
    asyncio.run(run_all(settings))


if __name__ == "__main__":
    main()
