"""Disk cache around any Embedder, keyed by model and text hash, so reruns cost nothing."""

import hashlib
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from ports.embedder import Embedder

BATCH_SIZE = 32


class _Entry(BaseModel):
    key: str
    vector: list[float]


class CachedEmbedder:
    """Queries and documents share the cache: no adapter in use treats them differently."""

    def __init__(self, inner: Embedder, cache_dir: Path) -> None:
        self._inner = inner
        self.model_id = inner.model_id
        self.dim = inner.dim
        slug = self.model_id.replace("/", "_").replace(":", "_")
        self._file = cache_dir / f"{slug}-{self.dim}.jsonl"
        self._vectors = self._load()

    def _load(self) -> dict[str, list[float]]:
        if not self._file.exists():
            return {}
        lines = self._file.read_text(encoding="utf-8").splitlines()
        entries = [_Entry.model_validate_json(line) for line in lines if line]
        return {entry.key: entry.vector for entry in entries}

    @property
    def uncached(self) -> Embedder:
        """The provider behind the cache, for timing what a new query costs."""
        return self._inner

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def missing(self, texts: Sequence[str]) -> list[str]:
        """Texts that would be sent to the provider, without duplicates."""
        return [t for t in dict.fromkeys(texts) if self._key(t) not in self._vectors]

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed_documents([text]))[0]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        todo = self.missing(texts)
        # Persist after every batch so an interrupted run keeps what it already paid for.
        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start : start + BATCH_SIZE]
            self._store(batch, await self._inner.embed_documents(batch))
        return [self._vectors[self._key(t)] for t in texts]

    def _store(self, texts: Sequence[str], vectors: Sequence[list[float]]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        with self._file.open("a", encoding="utf-8") as handle:
            for text, vector in zip(texts, vectors, strict=True):
                key = self._key(text)
                self._vectors[key] = vector
                handle.write(_Entry(key=key, vector=vector).model_dump_json() + "\n")
