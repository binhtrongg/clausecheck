"""Rerank the articles of a first stage with a cross-encoder."""

import asyncio
import logging

from ports.errors import PortError
from ports.reranker import Reranker
from retrieval.search import Candidate, CandidateSource, RetrievedArticle, group_by_article

logger = logging.getLogger(__name__)


class RerankingRetriever:
    def __init__(
        self, source: CandidateSource, reranker: Reranker, *, candidates: int, timeout_s: float
    ) -> None:
        self._source = source
        self._reranker = reranker
        self._candidates = candidates
        self._timeout_s = timeout_s
        self.law_id = source.law_id
        # Searches that kept the first stage's order because reranking failed.
        self.fallbacks = 0

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        """Rank the candidate articles by their best reranked chunk.

        Each article keeps the chunks the first stage would have put in the context, plus its
        best reranked chunk, so that only the ranking differs from the first stage. When the
        reranker fails or is too slow, the first stage's ranking is returned. A spending cap
        is not a failure of the reranker and still stops the run.
        """
        found = await self._source.candidates(question, self._candidates, top_k)
        if not found:
            return []
        try:
            ranked = await asyncio.wait_for(self._rank(question, found), self._timeout_s)
        except (PortError, TimeoutError) as exc:
            self.fallbacks += 1
            logger.warning("rerank failed, keeping the order before it: %s", type(exc).__name__)
            return [candidate.article for candidate in found[:top_k]]
        return ranked[:top_k]

    async def _rank(self, question: str, found: list[Candidate]) -> list[RetrievedArticle]:
        chunks = [chunk for candidate in found for chunk in candidate.pool]
        scored = await self._reranker.rerank(question, [c.text for c in chunks], len(chunks))
        context = {c.chunk_id for candidate in found for c in candidate.article.chunks}
        return [
            RetrievedArticle(
                article_no=article.article_no,
                score=article.score,
                chunks=tuple(
                    chunk
                    for position, chunk in enumerate(article.chunks)
                    if position == 0 or chunk.chunk_id in context
                ),
            )
            for article in group_by_article([(r.score, chunks[r.index]) for r in scored])
        ]
