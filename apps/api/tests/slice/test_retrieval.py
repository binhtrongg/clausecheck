"""Dense retrieval returns distinct articles, best chunk first."""

from collections.abc import Sequence

from ports.reranker import RerankResult
from retrieval.rerank import RerankingRetriever
from retrieval.search import DenseRetriever
from tests.slice.support import build_pipeline


class _PreferText:
    """Scores one text above the rest."""

    model_id = "fake/prefer-text"

    def __init__(self, text: str) -> None:
        self._text = text

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        scored = [RerankResult(i, float(doc == self._text)) for i, doc in enumerate(docs)]
        return sorted(scored, key=lambda r: -r.score)[:top_n]


async def test_reranking_reorders_dense_candidates_without_losing_chunks() -> None:
    dense = (await build_pipeline([])).retriever
    assert isinstance(dense, DenseRetriever)
    reranking = RerankingRetriever(dense, _PreferText("hai"), candidates=2, timeout_s=5)
    found = await reranking.search("một-hai", top_k=2)
    assert [a.article_no for a in found] == [2, 1]
    assert {c.text for c in found[1].chunks} == {"một-một", "một-hai"}


async def test_top_k_counts_articles_not_chunks() -> None:
    retriever = (await build_pipeline([])).retriever
    found = await retriever.search("một-hai", top_k=2)
    assert [a.article_no for a in found] == [1, 2]
    assert found[0].chunks[0].text == "một-hai"
    assert len(found[0].chunks) == 2
