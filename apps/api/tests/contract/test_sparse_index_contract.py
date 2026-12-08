"""Contract tests shared by every SparseIndex adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.bm25 import BM25Index, syllables
from adapters.fakes.sparse_index import InMemorySparseIndex
from adapters.pyvi_words import words
from ports.sparse_index import SparseIndex

ADAPTERS: list[Callable[[], SparseIndex]] = [
    InMemorySparseIndex,
    lambda: BM25Index(syllables),
    lambda: BM25Index(words),
]


@pytest.fixture(params=ADAPTERS, ids=["memory", "bm25-syllable", "bm25-word"])
def index(request: pytest.FixtureRequest) -> SparseIndex:
    factory: Callable[[], SparseIndex] = request.param
    return factory()


async def test_finds_matching_document(index: SparseIndex) -> None:
    await index.add({"d1": "thời gian thử việc", "d2": "tiền lương tối thiểu"})
    hits = await index.search("thử việc", top_k=5)
    assert [h.id for h in hits] == ["d1"]


async def test_respects_top_k_and_descending_order(index: SparseIndex) -> None:
    await index.add({"d1": "nghỉ phép năm", "d2": "nghỉ phép năm có lương", "d3": "tiền lương"})
    hits = await index.search("nghỉ phép năm lương", top_k=2)
    assert len(hits) <= 2
    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True)


async def test_no_match_returns_empty(index: SparseIndex) -> None:
    await index.add({"d1": "thử việc"})
    assert await index.search("bảo hiểm", top_k=3) == []


async def test_re_adding_overwrites(index: SparseIndex) -> None:
    await index.add({"d1": "thử việc"})
    await index.add({"d1": "sa thải"})
    assert await index.search("thử việc", top_k=3) == []
    assert [h.id for h in await index.search("sa thải", top_k=3)] == ["d1"]
