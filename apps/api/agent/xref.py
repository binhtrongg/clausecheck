"""Fetches the articles that what was found refers to, one level deep."""

import logging
from collections.abc import Callable, Sequence

from retrieval.search import RetrievedArticle
from retrieval.xref import ReferenceGraph, referenced

logger = logging.getLogger(__name__)


class CrossReferences:
    def __init__(
        self,
        graph: ReferenceGraph,
        fetch: Callable[[int], RetrievedArticle | None],
        *,
        max_per_call: int,
    ) -> None:
        self._graph = graph
        self._fetch = fetch
        self._max_per_call = max_per_call

    def expand(self, searched: Sequence[int], have: set[int]) -> tuple[RetrievedArticle, ...]:
        """`searched` are the articles a search or a read returned, never fetched references:
        their references are not followed, which keeps the depth at one."""
        numbers = referenced(self._graph, searched, have, limit=self._max_per_call)
        found = (self._fetch(number) for number in numbers)
        articles = tuple(article for article in found if article)
        if articles:
            logger.info("cross-references: %d articles added", len(articles))
        return articles
