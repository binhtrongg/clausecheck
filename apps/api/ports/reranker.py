"""Reranker port: reorders candidate documents by relevance to a query."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RerankResult:
    """`index` is the position in the input list."""

    index: int
    score: float


class Reranker(Protocol):
    model_id: str

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]: ...
