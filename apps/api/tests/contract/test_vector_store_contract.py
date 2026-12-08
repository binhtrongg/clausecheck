"""Contract tests shared by every VectorStore adapter. Add new adapters to ADAPTERS."""

from collections.abc import Callable

import pytest

from adapters.fakes.vector_store import InMemoryVectorStore
from ports.errors import CollectionMismatchError
from ports.vector_store import VectorPoint, VectorStore

ADAPTERS: list[Callable[[], VectorStore]] = [InMemoryVectorStore]


@pytest.fixture(params=ADAPTERS, ids=["memory"])
def store(request: pytest.FixtureRequest) -> VectorStore:
    factory: Callable[[], VectorStore] = request.param
    return factory()


async def test_ensure_collection_is_idempotent(store: VectorStore) -> None:
    await store.ensure_collection("laws", dim=2, embedder_id="m1")
    await store.ensure_collection("laws", dim=2, embedder_id="m1")


async def test_ensure_collection_rejects_different_embedder(store: VectorStore) -> None:
    await store.ensure_collection("laws", dim=2, embedder_id="m1")
    with pytest.raises(CollectionMismatchError):
        await store.ensure_collection("laws", dim=2, embedder_id="m2")


async def test_ensure_collection_rejects_different_dim(store: VectorStore) -> None:
    await store.ensure_collection("laws", dim=2, embedder_id="m1")
    with pytest.raises(CollectionMismatchError):
        await store.ensure_collection("laws", dim=3, embedder_id="m1")


async def test_search_returns_nearest_first(store: VectorStore) -> None:
    await store.ensure_collection("laws", dim=2, embedder_id="m1")
    await store.upsert(
        "laws",
        [
            VectorPoint(id="near", vector=[1.0, 0.0], payload={}),
            VectorPoint(id="far", vector=[0.0, 1.0], payload={}),
        ],
    )
    hits = await store.search("laws", [0.9, 0.1], top_k=2)
    assert [h.id for h in hits] == ["near", "far"]


async def test_filters_match_payload_exactly(store: VectorStore) -> None:
    await store.ensure_collection("att", dim=2, embedder_id="m1")
    await store.upsert(
        "att",
        [
            VectorPoint(id="a", vector=[1.0, 0.0], payload={"user_id": "u1"}),
            VectorPoint(id="b", vector=[1.0, 0.0], payload={"user_id": "u2"}),
        ],
    )
    hits = await store.search("att", [1.0, 0.0], top_k=10, filters={"user_id": "u1"})
    assert [h.id for h in hits] == ["a"]


async def test_delete_reports_count(store: VectorStore) -> None:
    await store.ensure_collection("att", dim=2, embedder_id="m1")
    await store.upsert(
        "att",
        [
            VectorPoint(id="a", vector=[1.0, 0.0], payload={"doc_id": "d1"}),
            VectorPoint(id="b", vector=[0.0, 1.0], payload={"doc_id": "d2"}),
        ],
    )
    assert await store.delete("att", {"doc_id": "d1"}) == 1
    assert [h.id for h in await store.search("att", [1.0, 0.0], top_k=10)] == ["b"]
