"""Contract tests shared by every Reranker adapter. Add new adapters to ADAPTERS."""

import json
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from adapters.cached_reranker import CachedReranker
from adapters.fakes.clock import FixedClock
from adapters.no_rerank import NoRerank
from adapters.providers.cloudflare import CloudflareReranker
from adapters.providers.http import ProviderHttp
from adapters.providers.usage import Caps, UsageMeter
from ports.reranker import Reranker


def _score_by_position(request: httpx.Request) -> httpx.Response:
    count = len(json.loads(request.content)["contexts"])
    scores = [{"id": i, "score": 1 / (i + 1)} for i in range(count)]
    meta = {"cost_metric_value_1": 1, "neurons": 0.1}
    return httpx.Response(200, json={"result": {"response": scores, "meta": meta}})


def _cloudflare_stubbed() -> Reranker:
    clock = FixedClock(datetime(2026, 12, 8, tzinfo=UTC))
    return CloudflareReranker(
        ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(_score_by_position))),
        UsageMeter(clock, Caps(1, 1, 1), None),
        base_url="http://cf/ai",
        model_id="@cf/r",
        neurons_per_mtok=1,
        usd_per_mtok=1,
    )


def _cached() -> Reranker:
    return CachedReranker(_cloudflare_stubbed(), Path(tempfile.mkdtemp()) / "scores.jsonl")


ADAPTERS: list[Callable[[], Reranker]] = [NoRerank, _cloudflare_stubbed, _cached]


@pytest.fixture(params=ADAPTERS, ids=["none", "cloudflare", "cached"])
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
