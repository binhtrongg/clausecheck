"""Which articles an article sends the reader to, and which of them to fetch as well.

The references are read from the law's text at ingestion (`refs` in articles.jsonl), so using
them needs no embedding and no model call.
"""

import re
from collections.abc import Mapping, Sequence

# "khoản 5 Điều 42", "các khoản 1, 2 và khoản 3 của Điều 5": the clauses a reference names.
_NAMED_CLAUSES = (
    r"khoản\s+(\d+[a-zđ]?(?:\s*(?:,|và|hoặc)\s*(?:khoản\s+)?\d+[a-zđ]?)*)"
    r"\s+(?:của\s+)?Điều\s+{article}\b"
)

ReferenceGraph = Mapping[int, Sequence[int]]


def reference_graph(refs: Mapping[int, Sequence[int]]) -> dict[int, tuple[int, ...]]:
    """References to other articles of the law: no self-reference, nothing that is not there."""
    return {
        article: tuple(no for no in dict.fromkeys(cited) if no != article and no in refs)
        for article, cited in refs.items()
    }


def named_clauses(text: str, article: int) -> set[str]:
    """The clause numbers `text` names when it refers to `article`; empty when it names none."""
    found = re.findall(_NAMED_CLAUSES.format(article=article), text, re.IGNORECASE)
    return {number for group in found for number in re.findall(r"\d+[a-zđ]?", group)}


def citation_counts(graph: ReferenceGraph, sources: Sequence[int]) -> dict[int, int]:
    """How many of `sources` cite each article, in the order the articles were first cited."""
    citing: dict[int, int] = {}
    for source in dict.fromkeys(sources):
        for number in graph.get(source, ()):
            citing[number] = citing.get(number, 0) + 1
    return citing


def referenced(
    graph: ReferenceGraph, sources: Sequence[int], have: set[int], *, limit: int
) -> list[int]:
    """At most `limit` articles that `sources` cite and `have` lacks.

    `sources` are in the order they were found. An article cited by more of them comes first,
    then one cited by an earlier source, so that an article which lists many others does not
    take every place only for being first.
    """
    citing = {n: c for n, c in citation_counts(graph, sources).items() if n not in have}
    # The sort is stable, so equal counts keep the order of the sources.
    return sorted(citing, key=lambda number: -citing[number])[:limit]
