"""Per-question comparison of two retrieval runs."""

from collections.abc import Sequence

from pydantic import BaseModel

from eval.metrics.retrieval import Ranking, recall_at_k


class Change(BaseModel):
    k: int
    better: list[str]
    same: list[str]
    worse: list[str]


def compare(baseline: Sequence[Ranking], candidate: Sequence[Ranking], k: int) -> Change:
    """Compare recall@k question by question; questions without expected articles are skipped."""
    before = {r.id: r for r in baseline}
    if before.keys() != {r.id for r in candidate}:
        raise ValueError("the two runs do not cover the same questions")
    change = Change(k=k, better=[], same=[], worse=[])
    for ranking in candidate:
        old = recall_at_k(before[ranking.id].expected, before[ranking.id].ranked, k)
        new = recall_at_k(ranking.expected, ranking.ranked, k)
        if old is None or new is None:
            continue
        bucket = change.better if new > old else change.worse if new < old else change.same
        bucket.append(ranking.id)
    return change
