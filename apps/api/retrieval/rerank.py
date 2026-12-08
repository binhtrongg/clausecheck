"""Rerank the articles found by dense search with a cross-encoder."""

from ports.reranker import Reranker
from retrieval.search import (
    CHUNKS_PER_ARTICLE,
    DenseRetriever,
    RetrievedArticle,
    group_by_article,
)


class RerankingRetriever:
    def __init__(self, dense: DenseRetriever, reranker: Reranker, *, candidates: int) -> None:
        self._dense = dense
        self._reranker = reranker
        self._candidates = candidates
        self.law_id = dense.law_id

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        """Rank the dense candidate articles by their best reranked chunk.

        Each article keeps the chunks plain dense search would have put in the context, plus
        its best reranked chunk, so that only the ranking differs from the dense baseline.
        """
        hits = await self._dense.hits(question, self._candidates * CHUNKS_PER_ARTICLE)
        articles = group_by_article(hits)[: self._candidates]
        chunks = [chunk for article in articles for chunk in article.chunks]
        if not chunks:
            return []
        scored = await self._reranker.rerank(question, [c.text for c in chunks], len(chunks))
        ranked = group_by_article([(r.score, chunks[r.index]) for r in scored])
        dense_context = {chunk.chunk_id for _, chunk in hits[: top_k * CHUNKS_PER_ARTICLE]}
        return [
            RetrievedArticle(
                article_no=article.article_no,
                score=article.score,
                chunks=tuple(
                    chunk
                    for position, chunk in enumerate(article.chunks)
                    if position == 0 or chunk.chunk_id in dense_context
                ),
            )
            for article in ranked[:top_k]
        ]
