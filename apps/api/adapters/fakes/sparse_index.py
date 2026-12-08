"""Fake sparse index: in-memory token-overlap scoring."""

from collections.abc import Mapping

from ports.types import Scored


def _tokens(text: str) -> set[str]:
    return set(text.lower().split())


class InMemorySparseIndex:
    def __init__(self) -> None:
        self._docs: dict[str, set[str]] = {}

    async def add(self, docs: Mapping[str, str]) -> None:
        for doc_id, text in docs.items():
            self._docs[doc_id] = _tokens(text)

    async def search(self, query: str, top_k: int) -> list[Scored]:
        query_tokens = _tokens(query)
        hits = [
            Scored(id=doc_id, score=float(len(query_tokens & tokens)))
            for doc_id, tokens in self._docs.items()
            if query_tokens & tokens
        ]
        hits.sort(key=lambda h: (-h.score, h.id))
        return hits[:top_k]
