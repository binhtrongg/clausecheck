"""A rerank call cut off by the timeout still reaches the ledger, without its content."""

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from adapters.fakes.clock import FixedClock
from adapters.providers.cloudflare import CloudflareReranker
from adapters.providers.http import ProviderHttp
from adapters.providers.usage import Caps, UsageMeter
from app.config import Settings
from retrieval.rerank import RerankingRetriever
from retrieval.search import DenseRetriever
from tests.slice.support import build_pipeline

NEURONS_PER_MTOK = 283.0
USD_PER_MTOK = 0.003


async def _never(request: httpx.Request) -> httpx.Response:
    await asyncio.sleep(10)
    raise AssertionError("the call should have been cancelled")


def _reranker(meter: UsageMeter) -> CloudflareReranker:
    http = ProviderHttp(httpx.AsyncClient(transport=httpx.MockTransport(_never)))
    return CloudflareReranker(
        http,
        meter,
        base_url="https://example.invalid/ai",
        model_id="rerank-model",
        neurons_per_mtok=NEURONS_PER_MTOK,
        usd_per_mtok=USD_PER_MTOK,
    )


def test_the_default_timeout_is_three_seconds_and_can_be_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings.model_fields["rerank_timeout_s"].default == 3.0
    monkeypatch.setenv("CLAUSECHECK_RERANK_TIMEOUT_S", "1.5")
    assert Settings().rerank_timeout_s == 1.5


async def test_a_timed_out_rerank_is_estimated_in_the_ledger_and_logged_without_content(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    ledger = tmp_path / "usage.json"
    meter = UsageMeter(FixedClock(datetime(2026, 12, 11, tzinfo=UTC)), Caps(1, 1, 10_000), ledger)
    dense = (await build_pipeline([])).retriever
    assert isinstance(dense, DenseRetriever)
    retriever = RerankingRetriever(dense, _reranker(meter), candidates=2, timeout_s=0.05)
    question = "câu-hỏi-riêng-tư một-hai"
    with meter.run_scope() as usage, caplog.at_level(logging.WARNING):
        found = await retriever.search(question, 2)
    assert found == await dense.search(question, 2)
    assert (usage.requests, usage.estimated_requests) == (1, 1)
    assert usage.input_tokens > 0 and usage.neurons > 0 and usage.cost_usd > 0
    assert meter.neurons_today() == usage.neurons
    assert ledger.exists()
    assert "abandoned" in caplog.text
    assert "riêng-tư" not in caplog.text
    assert found[0].chunks[0].text not in caplog.text
