"""In-memory Okapi BM25 over a pluggable tokenizer."""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping

from ports.types import Scored

Tokenizer = Callable[[str], list[str]]

# The usual Okapi defaults; not tuned on this corpus.
K1 = 1.2
B = 0.75
_TOKEN = re.compile(r"\w+")


def syllables(text: str) -> list[str]:
    """Lowercased syllables; Vietnamese separates syllables, not words, with spaces."""
    return _TOKEN.findall(unicodedata.normalize("NFC", text).lower())


class BM25Index:
    def __init__(self, tokenizer: Tokenizer) -> None:
        self._tokenize = tokenizer
        self._docs: dict[str, Counter[str]] = {}
        self._frequency: Counter[str] = Counter()
        self._total_length = 0

    async def add(self, docs: Mapping[str, str]) -> None:
        for doc_id, text in docs.items():
            if (old := self._docs.get(doc_id)) is not None:
                self._frequency.subtract(old.keys())
                self._total_length -= old.total()
            counts = Counter(self._tokenize(text))
            self._docs[doc_id] = counts
            self._frequency.update(counts.keys())
            self._total_length += counts.total()

    async def search(self, query: str, top_k: int) -> list[Scored]:
        if not self._docs:
            return []
        average = self._total_length / len(self._docs)
        weights = {term: self._idf(term) for term in set(self._tokenize(query))}
        hits = []
        for doc_id, counts in self._docs.items():
            norm = K1 * (1 - B + B * counts.total() / average)
            score = sum(
                weight * counts[term] * (K1 + 1) / (counts[term] + norm)
                for term, weight in weights.items()
                if counts[term]
            )
            if score > 0:
                hits.append(Scored(id=doc_id, score=score))
        hits.sort(key=lambda h: (-h.score, h.id))
        return hits[:top_k]

    def _idf(self, term: str) -> float:
        # The "+ 1" keeps the weight positive for terms found in most documents.
        found = self._frequency[term]
        return math.log((len(self._docs) - found + 0.5) / (found + 0.5) + 1)
