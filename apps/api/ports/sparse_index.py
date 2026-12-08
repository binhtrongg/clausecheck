"""SparseIndex port: keyword search (BM25 or equivalent)."""

from collections.abc import Mapping
from typing import Protocol

from ports.types import Scored


class SparseIndex(Protocol):
    async def add(self, docs: Mapping[str, str]) -> None:
        """Add documents as {id: text}. Re-adding an id overwrites it."""
        ...

    async def search(self, query: str, top_k: int) -> list[Scored]:
        """Return at most `top_k` hits, sorted by score descending, only for matching docs."""
        ...
