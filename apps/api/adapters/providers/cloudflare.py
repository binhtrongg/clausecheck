"""Embedder and Reranker adapters for Cloudflare Workers AI, POST /ai/run/<model>."""

import asyncio
import logging
from collections.abc import Sequence

from pydantic import BaseModel

from adapters.providers.http import ProviderHttp
from adapters.providers.usage import UsageMeter
from ports.errors import PortError
from ports.reranker import RerankResult

logger = logging.getLogger(__name__)

# Pessimistic for Vietnamese, so the quota check before a call errs on the safe side.
CHARS_PER_TOKEN = 2
RERANK_BATCH_SIZE = 50
# One probe billed exactly 512 tokens per pair whatever its length, so quota checks assume it.
RERANK_TOKENS_PER_PAIR = 512


class _Request(BaseModel):
    text: list[str]


class _Meta(BaseModel):
    cost_metric_value_1: int  # input tokens
    neurons: float


class _Result(BaseModel):
    data: list[list[float]]
    meta: _Meta


class _Response(BaseModel):
    result: _Result


class CloudflareEmbedder:
    def __init__(
        self,
        http: ProviderHttp,
        meter: UsageMeter,
        *,
        base_url: str,
        model_id: str,
        dim: int,
        neurons_per_mtok: float,
        usd_per_mtok: float,
    ) -> None:
        self._http = http
        self._meter = meter
        self._url = f"{base_url.rstrip('/')}/run/{model_id}"
        self.model_id = model_id
        self.dim = dim
        self._neurons_per_mtok = neurons_per_mtok
        self._usd_per_mtok = usd_per_mtok

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([text]))[0]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        tokens = sum(map(len, texts)) / CHARS_PER_TOKEN
        self._meter.check(neurons=tokens * self._neurons_per_mtok / 1_000_000)
        response = await self._http.post(self._url, _Request(text=list(texts)), _Response)
        meta = response.result.meta
        # The list price is recorded although the free daily allocation is not billed.
        self._meter.record(
            input_tokens=meta.cost_metric_value_1,
            cost_usd=meta.cost_metric_value_1 * self._usd_per_mtok / 1_000_000,
            neurons=meta.neurons,
        )
        vectors = response.result.data
        if len(vectors) != len(texts):
            raise PortError(f"asked for {len(texts)} embeddings, got {len(vectors)}")
        if any(len(vector) != self.dim for vector in vectors):
            raise PortError(f"{self.model_id} returned a vector whose size is not {self.dim}")
        return vectors


class _Context(BaseModel):
    text: str


class _RerankRequest(BaseModel):
    query: str
    contexts: list[_Context]


class _Score(BaseModel):
    id: int
    score: float


class _RerankResult(BaseModel):
    response: list[_Score]
    meta: _Meta


class _RerankResponse(BaseModel):
    result: _RerankResult


class CloudflareReranker:
    def __init__(
        self,
        http: ProviderHttp,
        meter: UsageMeter,
        *,
        base_url: str,
        model_id: str,
        neurons_per_mtok: float,
        usd_per_mtok: float,
    ) -> None:
        self._http = http
        self._meter = meter
        self._url = f"{base_url.rstrip('/')}/run/{model_id}"
        self.model_id = model_id
        self._neurons_per_mtok = neurons_per_mtok
        self._usd_per_mtok = usd_per_mtok

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        results: list[RerankResult] = []
        # Each pair is scored on its own, so scores from different batches are comparable.
        for start in range(0, len(docs), RERANK_BATCH_SIZE):
            batch = docs[start : start + RERANK_BATCH_SIZE]
            results += [
                RerankResult(index=start + item.id, score=item.score)
                for item in await self._score(query, batch)
            ]
        results.sort(key=lambda r: (-r.score, r.index))
        return results[:top_n]

    async def _score(self, query: str, docs: Sequence[str]) -> list[_Score]:
        tokens = len(docs) * RERANK_TOKENS_PER_PAIR
        self._meter.check(neurons=tokens * self._neurons_per_mtok / 1_000_000)
        request = _RerankRequest(query=query, contexts=[_Context(text=d) for d in docs])
        try:
            response = await self._http.post(self._url, request, _RerankResponse)
        except asyncio.CancelledError:
            self._record_abandoned(len(docs))
            raise
        meta = response.result.meta
        self._meter.record(
            input_tokens=meta.cost_metric_value_1,
            cost_usd=meta.cost_metric_value_1 * self._usd_per_mtok / 1_000_000,
            neurons=meta.neurons,
        )
        scores = response.result.response
        if sorted(item.id for item in scores) != list(range(len(docs))):
            raise PortError(f"{self.model_id} did not score each of {len(docs)} documents once")
        return scores

    def _record_abandoned(self, pairs: int) -> None:
        """Count a call cancelled before its reply (timeout or the run being stopped).

        The provider may still bill it and will not tell us, so the estimate goes to the
        ledger. Only counts are logged, never the query or the documents.
        """
        tokens = pairs * RERANK_TOKENS_PER_PAIR
        neurons = tokens * self._neurons_per_mtok / 1_000_000
        self._meter.record(
            input_tokens=tokens,
            cost_usd=tokens * self._usd_per_mtok / 1_000_000,
            neurons=neurons,
            estimated=True,
        )
        logger.warning(
            "rerank call abandoned before a reply: %d pairs, %.1f neurons estimated",
            pairs,
            neurons,
        )
