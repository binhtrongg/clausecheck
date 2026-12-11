import asyncio
from collections.abc import Sequence

import pytest

from ports.errors import BudgetExceededError, PortError
from ports.reranker import RerankResult
from retrieval.rerank import RerankingRetriever
from retrieval.search import DenseRetriever
from tests.slice.support import build_pipeline


class _Failing:
    model_id = "fake/failing"

    def __init__(self, error: Exception | None = None, delay_s: float = 0.0) -> None:
        self._error = error
        self._delay_s = delay_s

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        await asyncio.sleep(self._delay_s)
        if self._error:
            raise self._error
        return [RerankResult(i, float(i)) for i in reversed(range(len(docs)))]


async def _dense() -> DenseRetriever:
    dense = (await build_pipeline([])).retriever
    assert isinstance(dense, DenseRetriever)
    return dense


@pytest.mark.parametrize("reranker", [_Failing(PortError("down")), _Failing(delay_s=1.0)])
async def test_a_failed_or_late_rerank_keeps_the_order_before_it(reranker: _Failing) -> None:
    dense = await _dense()
    retriever = RerankingRetriever(dense, reranker, candidates=2, timeout_s=0.01)
    assert await retriever.search("một-hai", 2) == await dense.search("một-hai", 2)
    assert retriever.fallbacks == 1


async def test_a_spending_cap_is_not_swallowed() -> None:
    reranker = _Failing(BudgetExceededError("cap"))
    retriever = RerankingRetriever(await _dense(), reranker, candidates=2, timeout_s=1)
    with pytest.raises(BudgetExceededError):
        await retriever.search("một-hai", 2)
