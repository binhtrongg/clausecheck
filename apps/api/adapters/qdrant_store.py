"""VectorStore adapter for Qdrant (cosine distance)."""

import logging
import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager

import httpx
from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http.exceptions import (
    ApiException,
    ResponseHandlingException,
    UnexpectedResponse,
)

from ports.errors import CollectionMismatchError, IndexMissingError, PortError, VectorStoreError
from ports.types import Scored
from ports.vector_store import VectorPoint

logger = logging.getLogger(__name__)

NOT_FOUND = 404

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


@asynccontextmanager
async def _wrapped(operation: str) -> AsyncIterator[None]:
    """Turn the library's errors into VectorStoreError; only the error type is logged."""
    try:
        yield
    except UnexpectedResponse as exc:
        logger.error("qdrant %s: HTTP %s", operation, exc.status_code)
        if exc.status_code == NOT_FOUND:
            raise IndexMissingError() from None
        raise VectorStoreError("failed") from None
    except ResponseHandlingException as exc:
        logger.error("qdrant %s: %s", operation, type(exc.source).__name__)
        timed_out = isinstance(exc.source, httpx.TimeoutException)
        raise VectorStoreError("timeout" if timed_out else "unreachable") from None
    except ApiException as exc:
        logger.error("qdrant %s: %s", operation, type(exc).__name__)
        raise VectorStoreError("failed") from None


class QdrantVectorStore:
    def __init__(self, client: AsyncQdrantClient) -> None:
        self._client = client

    async def ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
        async with _wrapped("ensure_collection"):
            await self._ensure_collection(name, dim, embedder_id)

    async def _ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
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
        async with _wrapped("upsert"):
            await self._client.upsert(collection, points=structs, wait=True)

    async def search(
        self,
        collection: str,
        vector: Sequence[float],
        top_k: int,
        filters: Mapping[str, object] | None = None,
    ) -> list[Scored]:
        async with _wrapped("search"):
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
        async with _wrapped("delete"):
            found = await self._client.count(collection, count_filter=selector, exact=True)
            await self._client.delete(
                collection, points_selector=models.FilterSelector(filter=selector), wait=True
            )
        return found.count
