"""Contract tests shared by every Embedder adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.embedder import FakeEmbedder
from ports.embedder import Embedder

ADAPTERS: list[Callable[[], Embedder]] = [lambda: FakeEmbedder(dim=8)]


@pytest.fixture(params=ADAPTERS, ids=["fake"])
def embedder(request: pytest.FixtureRequest) -> Embedder:
    factory: Callable[[], Embedder] = request.param
    return factory()


async def test_vector_has_declared_dim(embedder: Embedder) -> None:
    vec = await embedder.embed_query("thử việc")
    assert len(vec) == embedder.dim


async def test_embedding_is_deterministic(embedder: Embedder) -> None:
    assert await embedder.embed_query("hợp đồng") == await embedder.embed_query("hợp đồng")


async def test_batch_matches_single_queries(embedder: Embedder) -> None:
    texts = ["điều 25", "điều 36"]
    batch = await embedder.embed_documents(texts)
    assert len(batch) == len(texts)
    assert batch[0] == await embedder.embed_query(texts[0])
    assert batch[1] == await embedder.embed_query(texts[1])


async def test_vectors_are_non_zero(embedder: Embedder) -> None:
    vec = await embedder.embed_query("")
    assert any(x != 0.0 for x in vec)
