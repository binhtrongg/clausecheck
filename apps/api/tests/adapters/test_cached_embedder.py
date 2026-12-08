"""The embedding cache never sends the same text twice, even across processes."""

from collections.abc import Sequence
from pathlib import Path

from adapters.cached_embedder import CachedEmbedder
from adapters.fakes.embedder import FakeEmbedder


class _Counting(FakeEmbedder):
    def __init__(self) -> None:
        super().__init__(dim=4)
        self.sent: list[str] = []

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.sent.extend(texts)
        return await super().embed_documents(texts)


async def test_cached_texts_are_not_sent_again(tmp_path: Path) -> None:
    first = _Counting()
    vectors = await CachedEmbedder(first, tmp_path).embed_documents(["a", "b", "a"])
    assert first.sent == ["a", "b"]

    second = _Counting()
    reloaded = CachedEmbedder(second, tmp_path)
    assert await reloaded.embed_documents(["a", "b", "a"]) == vectors
    assert await reloaded.embed_query("c")
    assert second.sent == ["c"]
