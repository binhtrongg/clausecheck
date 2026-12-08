"""Reranker that keeps the input order. Used when config sets `reranker: none`."""

from collections.abc import Sequence

from ports.reranker import RerankResult


class NoRerank:
    model_id = "none"

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        count = min(top_n, len(docs))
        # Scores decrease with position, which satisfies the "descending score" contract.
        return [RerankResult(index=i, score=float(len(docs) - i)) for i in range(count)]
