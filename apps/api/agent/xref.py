"""Fetches the articles that what was found refers to, one level deep."""

import logging
from collections.abc import Callable, Sequence

from retrieval.catalog import LawChunk
from retrieval.search import RetrievedArticle
from retrieval.xref import ReferenceGraph, citation_counts, named_clauses, referenced

logger = logging.getLogger(__name__)

PARTIAL_NOTE = "(Chỉ trích một phần Điều {article}, các khoản khác không đưa vào đây.)"


class CrossReferences:
    def __init__(
        self,
        graph: ReferenceGraph,
        fetch: Callable[[int], RetrievedArticle | None],
        *,
        max_per_call: int,
        max_chars: int,
    ) -> None:
        self._graph = graph
        self._fetch = fetch
        self._max_per_call = max_per_call
        self._max_chars = max_chars

    def expand(self, searched: Sequence[int], have: set[int]) -> tuple[RetrievedArticle, ...]:
        """`searched` are the articles a search or a read returned, never fetched references:
        their references are not followed, which keeps the depth at one."""
        numbers = referenced(self._graph, searched, have, limit=self._max_per_call)
        found = (self._fetch(number) for number in numbers)
        articles = tuple(self._clip(article, searched) for article in found if article)
        if articles:
            logger.info("cross-references: %d articles added", len(articles))
        return articles

    def citations(self, searched: Sequence[int]) -> dict[int, int]:
        return citation_counts(self._graph, searched)

    def _clip(self, article: RetrievedArticle, sources: Sequence[int]) -> RetrievedArticle:
        """A long article keeps the clauses the references name, or else its first ones.

        Whole clauses only: half a clause could read as the opposite of the rule.
        """
        if sum(len(chunk.text) for chunk in article.chunks) <= self._max_chars:
            return article
        named = self._named(article.article_no, sources)
        wanted = [c for c in article.chunks if c.clause_no in named] or list(article.chunks)
        kept: list[LawChunk] = []
        size = 0
        for chunk in wanted:
            size += len(chunk.text)
            if kept and size > self._max_chars:
                break
            kept.append(chunk)
        note = PARTIAL_NOTE.format(article=article.article_no)
        kept[-1] = kept[-1].model_copy(update={"text": f"{kept[-1].text}\n{note}"})
        return RetrievedArticle(article.article_no, article.score, tuple(kept))

    def _named(self, article_no: int, sources: Sequence[int]) -> set[str]:
        citing = (no for no in sources if article_no in self._graph.get(no, ()))
        found = (self._fetch(no) for no in citing)
        text = "\n".join(c.text for source in found if source for c in source.chunks)
        return named_clauses(text, article_no)
