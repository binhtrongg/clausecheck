"""Dense retrieval: the top-k distinct articles for a question, with their matching chunks."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from ports.embedder import Embedder
from ports.vector_store import VectorStore
from retrieval.catalog import ChunkCatalog, LawChunk

# A long article is split into several chunks, so more chunks than articles are fetched.
CHUNKS_PER_ARTICLE = 10


@dataclass(frozen=True)
class RetrievedArticle:
    article_no: int
    score: float
    chunks: tuple[LawChunk, ...]


def article_numbers(articles: Sequence[RetrievedArticle]) -> list[int]:
    """The article numbers, in rank order: what a step reports as found."""
    return [article.article_no for article in articles]


class Retriever(Protocol):
    law_id: str

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]: ...


@dataclass(frozen=True)
class Candidate:
    """An article a later stage may reorder."""

    # With the chunks the context gets if the order is left as it is.
    article: RetrievedArticle
    # Every chunk the first stage matched: what a reranker reads.
    pool: tuple[LawChunk, ...]


class CandidateSource(Retriever, Protocol):
    async def candidates(self, question: str, count: int, top_k: int) -> list[Candidate]:
        """At most `count` articles, best first, for a context of `top_k` articles."""
        ...


def group_by_article(hits: Sequence[tuple[float, LawChunk]]) -> list[RetrievedArticle]:
    """Group ranked chunks into articles, ranked by their best chunk."""
    grouped: dict[int, list[tuple[float, LawChunk]]] = {}
    for score, chunk in hits:
        grouped.setdefault(chunk.article_no, []).append((score, chunk))
    return [
        RetrievedArticle(
            article_no=article_no,
            score=found[0][0],
            chunks=tuple(chunk for _, chunk in found),
        )
        for article_no, found in grouped.items()
    ]


class DenseRetriever:
    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        catalog: ChunkCatalog,
        *,
        collection: str,
        law_id: str,
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._catalog = catalog
        self._collection = collection
        self.law_id = law_id

    async def hits(self, question: str, limit: int) -> list[tuple[float, LawChunk]]:
        """The chunks nearest to the question, best first."""
        vector = await self._embedder.embed_query(question)
        found = await self._store.search(
            self._collection, vector, limit, filters={"law_id": self.law_id}
        )
        return [(hit.score, self._catalog.get(hit.id)) for hit in found]

    async def search(self, question: str, top_k: int) -> list[RetrievedArticle]:
        hits = await self.hits(question, top_k * CHUNKS_PER_ARTICLE)
        return group_by_article(hits)[:top_k]

    async def candidates(self, question: str, count: int, top_k: int) -> list[Candidate]:
        hits = await self.hits(question, count * CHUNKS_PER_ARTICLE)
        window = {chunk.chunk_id for _, chunk in hits[: top_k * CHUNKS_PER_ARTICLE]}
        found = []
        for article in group_by_article(hits)[:count]:
            kept = tuple(c for c in article.chunks if c.chunk_id in window) or article.chunks[:1]
            found.append(Candidate(replace(article, chunks=kept), article.chunks))
        return found
