"""The phrases that set an article apart from the others, found by counting alone."""

import math
from collections import Counter
from collections.abc import Sequence

from adapters.bm25 import syllables
from adapters.pyvi_words import words
from eval.lookup.articles import Article

TERMS_PER_ARTICLE = 3
# Words of several syllables that say nothing about what an article is about.
_STOP = frozenset({"bộ luật", "quy định", "trường hợp", "theo quy", "trong trường", "sau đây"})


def _phrases(text: str) -> list[str]:
    """The words of two syllables or more, as pyvi segments them."""
    found = []
    for token in words(text):
        parts = token.split("_")
        term = " ".join(parts)
        if len(parts) > 1 and all(part.isalpha() for part in parts) and term not in _STOP:
            found.append(term)
    return found


def salient_terms(articles: Sequence[Article]) -> dict[int, list[str]]:
    """For each article its highest tf-idf phrases that its title lacks and share no syllable."""
    counts = {a.article_no: Counter(_phrases(a.body)) for a in articles}
    in_articles = Counter(term for found in counts.values() for term in found)
    chosen: dict[int, list[str]] = {}
    for article in articles:
        title = " ".join(syllables(article.article_title))
        scored = sorted(
            counts[article.article_no].items(),
            key=lambda item: (-item[1] * math.log(len(articles) / in_articles[item[0]]), item[0]),
        )
        terms: list[str] = []
        used: set[str] = set()
        for term, _ in scored:
            if term in title or used & set(term.split()):
                continue
            terms.append(term)
            used |= set(term.split())
            if len(terms) == TERMS_PER_ARTICLE:
                break
        chosen[article.article_no] = terms
    return chosen
