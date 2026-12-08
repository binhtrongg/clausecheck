"""VectorStore adapter for Qdrant (cosine distance)."""

import uuid
from collections.abc import Mapping, Sequence

from qdrant_client import AsyncQdrantClient, models

from ports.errors import CollectionMismatchError, PortError
from ports.types import Scored
from ports.vector_store import VectorPoint

# Qdrant point ids must be integers or UUIDs, so the caller's id is kept in the payload.
ID_KEY = "_id"
EMBEDDER_KEY = "embedder_id"


def _point_id(point_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, point_id))


def _filter(filters: Mapping[str, object]) -> models.Filter:
    conditions: list[models.Condition] = []
    for key, value in filters.items():
        if not isinstance(value, str | int | bool):
            raise ValueError(f"filter {key!r}: only str, int and bool can be matched")
        conditions.append(models.FieldCondition(key=key, match=models.MatchValue(value=value)))
    return models.Filter(must=conditions)


class QdrantVectorStore:
    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client

    async def ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
        if not await self._client.collection_exists(name):
            await self._client.create_collection(
                name,
                vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
                metadata={EMBEDDER_KEY: embedder_id},
            )
            return
        config = (await self._client.get_collection(name)).config
        vectors = config.params.vectors
        size = vectors.size if isinstance(vectors, models.VectorParams) else None
        stored = (config.metadata or {}).get(EMBEDDER_KEY)
        if size != dim or stored != embedder_id:
            raise CollectionMismatchError(
                f"collection {name!r} has dim={size}, embedder_id={stored!r}"
            )

    async def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        structs = [
            models.PointStruct(
                id=_point_id(p.id),
                vector=list(p.vector),
                payload={**p.payload, ID_KEY: p.id},
            )
            for p in points
        ]
        await self._client.upsert(collection, points=structs, wait=True)

    async def search(
        self,
        collection: str,
        vector: Sequence[float],
        top_k: int,
        filters: Mapping[str, object] | None = None,
    ) -> list[Scored]:
        result = await self._client.query_points(
            collection,
            query=list(vector),
            limit=top_k,
            query_filter=_filter(filters) if filters else None,
            with_payload=[ID_KEY],
        )
        hits: list[Scored] = []
        for point in result.points:
            point_id = (point.payload or {}).get(ID_KEY)
            if not isinstance(point_id, str):
                raise PortError(f"point {point.id} in {collection!r} has no {ID_KEY}")
            hits.append(Scored(id=point_id, score=point.score))
        return hits

    async def delete(self, collection: str, filters: Mapping[str, object]) -> int:
        selector = _filter(filters)
        found = await self._client.count(collection, count_filter=selector, exact=True)
        await self._client.delete(
            collection, points_selector=models.FilterSelector(filter=selector), wait=True
        )
        return found.count
