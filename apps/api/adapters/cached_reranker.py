"""Disk cache of scores around a Reranker, keyed by model, query and document.

A cross-encoder scores each pair on its own, so a pair seen in one configuration of a
measurement need not be paid for again in the next.
"""

import hashlib
import time
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from ports.reranker import Reranker, RerankResult


class _Entry(BaseModel):
    key: str
    score: float


class CachedReranker:
    def __init__(self, inner: Reranker, cache_file: Path) -> None:
        self._inner = inner
        self.model_id = inner.model_id
        self._file = cache_file
        self._scores = self._load()
        # How long each call that reached the provider took.
        self.seconds: list[float] = []

    def _load(self) -> dict[str, float]:
        if not self._file.exists():
            return {}
        lines = self._file.read_text(encoding="utf-8").splitlines()
        entries = [_Entry.model_validate_json(line) for line in lines if line]
        return {entry.key: entry.score for entry in entries}

    def _key(self, query: str, doc: str) -> str:
        parts = "\0".join((self.model_id, query, doc))
        return hashlib.sha256(parts.encode("utf-8")).hexdigest()

    async def rerank(self, query: str, docs: Sequence[str], top_n: int) -> list[RerankResult]:
        todo = [d for d in dict.fromkeys(docs) if self._key(query, d) not in self._scores]
        if todo:
            since = time.perf_counter()
            scored = await self._inner.rerank(query, todo, len(todo))
            self.seconds.append(time.perf_counter() - since)
            self._store([(self._key(query, todo[r.index]), r.score) for r in scored])
        found = [RerankResult(i, self._scores[self._key(query, d)]) for i, d in enumerate(docs)]
        found.sort(key=lambda r: (-r.score, r.index))
        return found[:top_n]

    def _store(self, scored: Sequence[tuple[str, float]]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        with self._file.open("a", encoding="utf-8") as handle:
            for key, score in scored:
                self._scores[key] = score
                handle.write(_Entry(key=key, score=score).model_dump_json() + "\n")
