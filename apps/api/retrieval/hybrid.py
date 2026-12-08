"""Keyword search alone, or fused with dense search by reciprocal rank fusion (RRF).

Both rankings are fused per article, so a long article split into many chunks gets one vote.
"""

from collections.abc import Sequence

from ports.sparse_index import SparseIndex
from retrieval.catalog import ChunkCatalog, LawChunk
from retrieval.search import (
    CHUNKS_PER_ARTICLE,
    DenseRetriever,
    RetrievedArticle,
    group_by_article,
)


def rrf(rankings: Sequence[Sequence[int]], k: int) -> list[tuple[int, float]]:
    """Fuse ranked lists of article numbers; ties go to the better single rank."""
    scores: dict[int, float] = {}
    best: dict[int, int] = {}
    for ranking in rankings:
        for rank, article_no in enumerate(ranking, start=1):
            scores[article_no] = scores.get(article_no, 0.0) + 1 / (k + rank)
            best[article_no] = min(rank, best.get(article_no, rank))
    order = sorted(scores, key=lambda no: (-scores[no], best[no], no))
    return [(no, scores[no]) for no in order]


class SparseRetriever:
    def __init__(self, index: SparseIndex, catalog: ChunkCatalog, *, law_id: str) -> None:
        self._index = index
        self._catalog = catalog
        self._indexed = False
        self.law_id = law_id

    async def hits(self, question: str, limit: int) -> list[tuple[float, LawChunk]]:
        if not self._indexed:
            chunks = [c for c in self._catalog.chunks if c.law_id == self.law_id]
            await self._index.add({c.chunk_id: c.text for c in chunks})
            self._indexed = True
        found = await self._index.search(question, limit)
        return [(hit.score, self._catalog.get(hit.id)) for hit in found]

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        hits = await self.hits(question, top_k * CHUNKS_PER_ARTICLE)
        return group_by_article(hits)[:top_k]


class HybridRetriever:
    def __init__(
        self, dense: DenseRetriever, sparse: SparseRetriever, *, candidates: int, rrf_k: int
    ) -> None:
        self._dense = dense
        self._sparse = sparse
        self._candidates = candidates
        self._rrf_k = rrf_k
        self.law_id = dense.law_id

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        """Each article keeps its dense-window chunks plus its best keyword chunk."""
        limit = self._candidates * CHUNKS_PER_ARTICLE
        dense_hits = await self._dense.hits(question, limit)
        dense = group_by_article(dense_hits)[: self._candidates]
        sparse = group_by_article(await self._sparse.hits(question, limit))[: self._candidates]
        window = {c.chunk_id for _, c in dense_hits[: top_k * CHUNKS_PER_ARTICLE]}
        in_dense = {a.article_no: a.chunks for a in dense}
        in_sparse = {a.article_no: a.chunks for a in sparse}
        fused = rrf([[a.article_no for a in dense], [a.article_no for a in sparse]], self._rrf_k)
        found = []
        for article_no, score in fused[:top_k]:
            matched = [c for c in in_dense.get(article_no, ()) if c.chunk_id in window]
            matched += in_sparse.get(article_no, ())[:1]
            chunks = {c.chunk_id: c for c in matched or in_dense[article_no][:1]}
            found.append(RetrievedArticle(article_no, score, tuple(chunks.values())))
        return found
