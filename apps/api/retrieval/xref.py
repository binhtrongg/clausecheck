"""Which articles an article sends the reader to, and which of them to fetch as well.

The references are read from the law's text at ingestion (`refs` in articles.jsonl), so using
them needs no embedding and no model call.
"""

from collections.abc import Mapping, Sequence

ReferenceGraph = Mapping[int, Sequence[int]]


def reference_graph(refs: Mapping[int, Sequence[int]]) -> dict[int, tuple[int, ...]]:
    """References to other articles of the law: no self-reference, nothing that is not there."""
    return {
        article: tuple(no for no in dict.fromkeys(cited) if no != article and no in refs)
        for article, cited in refs.items()
    }


def referenced(
    graph: ReferenceGraph, sources: Sequence[int], have: set[int], *, limit: int
) -> list[int]:
    """At most `limit` articles that `sources` cite and `have` lacks.

    `sources` are in the order they were found. An article cited by more of them comes first,
    then one cited by an earlier source, so that an article which lists many others does not
    take every place only for being first.
    """
    citing: dict[int, int] = {}
    for source in dict.fromkeys(sources):
        for number in graph.get(source, ()):
            if number not in have:
                citing[number] = citing.get(number, 0) + 1
    # The sort is stable, so equal counts keep the order of the sources.
    return sorted(citing, key=lambda number: -citing[number])[:limit]
