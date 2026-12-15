"""Report near-duplicates between a candidate golden set and the existing questions.

Run from the repo root:
    uv run --project apps/api python scripts/golden_dedupe.py eval/golden/heldout_v2

Similarity is the cosine of TF-IDF weighted word unigrams and bigrams over lower-cased
text without diacritics, so common Vietnamese function words do not inflate it and text
typed without marks still matches. It is a screening aid: a human decides which pairs
are real duplicates.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from golden_models import GOLDEN_DIR, ROOT, Question, read_jsonl

REPORT_THRESHOLD = 0.30
TOP_PER_QUESTION = 1


def fold(text: str) -> str:
    """Lower-case and strip Vietnamese diacritics so typed-without-marks text matches."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", stripped)


def terms(text: str) -> Counter[str]:
    words = fold(text).split()
    return Counter(words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)])


def weigh(counts: Counter[str], document_frequency: Counter[str], total: int) -> dict[str, float]:
    return {
        term: count * math.log((1 + total) / (1 + document_frequency[term]))
        for term, count in counts.items()
    }


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    dot = sum(weight * right.get(term, 0.0) for term, weight in left.items())
    norm = math.sqrt(sum(v * v for v in left.values())) * math.sqrt(
        sum(v * v for v in right.values())
    )
    return dot / norm if norm else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_dir", type=Path)
    candidate_dir = (ROOT / parser.parse_args().candidate_dir).resolve()
    candidates = read_jsonl(candidate_dir / "questions.jsonl", Question)
    existing = read_jsonl(GOLDEN_DIR / "questions.jsonl", Question)
    counted = [(q, terms(q.question)) for q in [*existing, *candidates]]
    frequency = Counter(term for _, counts in counted for term in counts)
    weighted = {q.id: weigh(counts, frequency, len(counted)) for q, counts in counted}
    print("| candidate | existing | split | status | cosine |\n|---|---|---|---|---|")
    for candidate in candidates:
        own = weighted[candidate.id]
        scored = sorted(
            ((cosine(own, weighted[q.id]), q) for q in existing), key=lambda pair: -pair[0]
        )
        for score, match in scored[:TOP_PER_QUESTION]:
            if score >= REPORT_THRESHOLD:
                row = (candidate.id, match.id, match.split or "-", match.status, f"{score:.2f}")
                print("| " + " | ".join(row) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
