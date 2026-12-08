"""Embedder port: turns text into vectors."""

from collections.abc import Sequence
from typing import Protocol


class Embedder(Protocol):
    """Each adapter declares a fixed `model_id` and `dim`.

    A Qdrant collection records both; changing the embedder requires a new collection.
    """

    model_id: str
    dim: int

    async def embed_query(self, text: str) -> list[float]: ...

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...
