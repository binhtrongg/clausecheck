"""Contract tests shared by every VectorStore adapter. Add new adapters to the fixture."""

import uuid
from collections.abc import AsyncIterator, Callable, Mapping, Sequence

import pytest
from qdrant_client import AsyncQdrantClient

from adapters.fakes.vector_store import InMemoryVectorStore
from adapters.qdrant_store import QdrantVectorStore
from app.config import Settings
from ports.errors import CollectionMismatchError
from ports.types import Scored
from ports.vector_store import VectorPoint, VectorStore


class _IsolatedQdrant(QdrantVectorStore):
    """Real Qdrant, with a unique prefix per test so runs never share or touch collections."""

    def __init__(self) -> None:
        super().__init__(AsyncQdrantClient(url=Settings().qdrant_url))
        self._prefix = f"test-{uuid.uuid4().hex}-"
        self.created: list[str] = []

    async def ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
        full = self._prefix + name
        await super().ensure_collection(full, dim, embedder_id)
        self.created.append(full)

    async def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        await super().upsert(self._prefix + collection, points)

    async def search(
        self,
        collection: str,
        vector: Sequence[float],
        top_k: int,
        filters: Mapping[str, object] | None = None,
    ) -> list[Scored]:
        return await super().search(self._prefix + collection, vector, top_k, filters)

    async def delete(self, collection: str, filters: Mapping[str, object]) -> int:
        return await super().delete(self._prefix + collection, filters)

    async def drop(self) -> None:
        for name in set(self.created):
            await self._client.delete_collection(name)


@pytest.fixture(
    params=[
        pytest.param(InMemoryVectorStore, id="memory"),
        pytest.param(_IsolatedQdrant, id="qdrant", marks=pytest.mark.integration),
    ]
)
async def store(request: pytest.FixtureRequest) -> AsyncIterator[VectorStore]:
    factory: Callable[[], VectorStore] = request.param
    adapter = factory()
    yield adapter
    if isinstance(adapter, _IsolatedQdrant):
        await adapter.drop()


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
