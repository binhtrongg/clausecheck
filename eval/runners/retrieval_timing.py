"""Ports wrapped to time each step of one retrieval configuration."""

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from ports.embedder import Embedder
from ports.reranker import Reranker, RerankResult
from ports.sparse_index import SparseIndex
from ports.types import Scored
from retrieval.catalog import LawChunk
from retrieval.search import DenseRetriever


@dataclass
class StepClock:
    """Seconds spent in each step of one configuration."""

    steps: dict[str, list[float]] = field(default_factory=dict)
    reranked: int = 0

    def add(self, step: str, since: float) -> None:
        self.steps.setdefault(step, []).append(time.perf_counter() - since)


class MemoEmbedder:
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


class TimedDense(DenseRetriever):
    clock: StepClock

    async def hits(self, question: str, limit: int) -> list[tuple[float, LawChunk]]:
        since = time.perf_counter()
        found = await super().hits(question, limit)
        self.clock.add("vector", since)
        return found


class TimedSparse:
    def __init__(self, inner: SparseIndex, clock: StepClock) -> None:
        self._inner = inner
        self._clock = clock

    async def add(self, docs: Mapping[str, str]) -> None:
        await self._inner.add(docs)

    async def search(self, query: str, top_k: int) -> list[Scored]:
        since = time.perf_counter()
        found = await self._inner.search(query, top_k)
        self._clock.add("bm25", since)
        return found


class TimedReranker:
    def __init__(self, inner: Reranker, clock: StepClock) -> None:
        self._inner = inner
        self._clock = clock
        self.model_id = inner.model_id

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        since = time.perf_counter()
        found = await self._inner.rerank(query, docs, top_n)
        self._clock.add("rerank", since)
        self._clock.reranked += 1
        return found
