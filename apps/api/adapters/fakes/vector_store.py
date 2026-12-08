"""Fake vector store: in-memory collections with cosine similarity."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ports.errors import CollectionMismatchError, PortError
from ports.types import Scored
from ports.vector_store import VectorPoint


@dataclass
class _Collection:
    dim: int
    embedder_id: str
    points: dict[str, VectorPoint] = field(default_factory=dict)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _matches(payload: Mapping[str, Any], filters: Mapping[str, Any]) -> bool:
    return all(key in payload and payload[key] == value for key, value in filters.items())


class InMemoryVectorStore:
    def __init__(self) -> None:
        self._collections: dict[str, _Collection] = {}

    async def ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
        existing = self._collections.get(name)
        if existing is None:
            self._collections[name] = _Collection(dim=dim, embedder_id=embedder_id)
            return
        if existing.dim != dim or existing.embedder_id != embedder_id:
            raise CollectionMismatchError(
                f"collection {name!r} has dim={existing.dim}, embedder_id={existing.embedder_id!r}"
            )

    def _get(self, name: str) -> _Collection:
        if name not in self._collections:
            raise PortError(f"collection {name!r} does not exist")
        return self._collections[name]

    async def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        coll = self._get(collection)
        for point in points:
            if len(point.vector) != coll.dim:
                raise ValueError(f"vector length {len(point.vector)} != collection dim {coll.dim}")
            coll.points[point.id] = point

    async def search(
        self,
        collection: str,
        vector: Sequence[float],
        top_k: int,
        filters: Mapping[str, Any] | None = None,
    ) -> list[Scored]:
        coll = self._get(collection)
        conditions = filters or {}
        hits = [
            Scored(id=p.id, score=_cosine(vector, p.vector))
            for p in coll.points.values()
            if _matches(p.payload, conditions)
        ]
        hits.sort(key=lambda h: (-h.score, h.id))
        return hits[:top_k]

    async def delete(self, collection: str, filters: Mapping[str, Any]) -> int:
        coll = self._get(collection)
        doomed = [pid for pid, p in coll.points.items() if _matches(p.payload, filters)]
        for pid in doomed:
            del coll.points[pid]
        return len(doomed)
