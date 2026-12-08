"""VectorStore port: stores and searches vectors grouped in collections."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from ports.types import Scored


@dataclass(frozen=True)
class VectorPoint:
    id: str
    vector: Sequence[float]
    payload: Mapping[str, object]


class VectorStore(Protocol):
    async def ensure_collection(self, name: str, dim: int, embedder_id: str) -> None:
        """Create the collection if missing.

        If it exists with a different `dim` or `embedder_id`, raise CollectionMismatchError.
        """
        ...

    async def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None: ...

    async def search(
        self,
        collection: str,
        vector: Sequence[float],
        top_k: int,
        filters: Mapping[str, object] | None = None,
    ) -> list[Scored]:
        """Equality filter on payload: every key in `filters` must match."""
        ...

    async def delete(self, collection: str, filters: Mapping[str, object]) -> int:
        """Delete points matching `filters` and return how many were deleted."""
        ...
