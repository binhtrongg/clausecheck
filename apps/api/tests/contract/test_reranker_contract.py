"""Contract tests shared by every Reranker adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.no_rerank import NoRerank
from ports.reranker import Reranker

ADAPTERS: list[Callable[[], Reranker]] = [NoRerank]


@pytest.fixture(params=ADAPTERS, ids=["none"])
def reranker(request: pytest.FixtureRequest) -> Reranker:
    factory: Callable[[], Reranker] = request.param
    return factory()


async def test_returns_at_most_top_n_valid_unique_indices(reranker: Reranker) -> None:
    docs = ["a", "b", "c", "d"]
    results = await reranker.rerank("q", docs, top_n=2)
    indices = [r.index for r in results]
    assert len(results) <= 2
    assert len(set(indices)) == len(indices)
    assert all(0 <= i < len(docs) for i in indices)


async def test_scores_are_non_increasing(reranker: Reranker) -> None:
    results = await reranker.rerank("q", ["a", "b", "c"], top_n=3)
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


async def test_empty_input_gives_empty_output(reranker: Reranker) -> None:
    assert await reranker.rerank("q", [], top_n=5) == []
