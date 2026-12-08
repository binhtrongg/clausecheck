"""Article-level retrieval metrics. Questions without expected articles are not scored."""

from collections.abc import Sequence
from statistics import mean

from pydantic import BaseModel


def recall_at_k(expected: Sequence[int], ranked: Sequence[int], k: int) -> float | None:
    wanted = set(expected)
    if not wanted:
        return None
    return len(wanted & set(ranked[:k])) / len(wanted)


def reciprocal_rank(expected: Sequence[int], ranked: Sequence[int]) -> float | None:
    if not expected:
        return None
    return next((1 / i for i, no in enumerate(ranked, start=1) if no in expected), 0.0)


class Ranking(BaseModel):
    id: str
    group: str
    expected: list[int]
    # Subset of `expected`; empty when the run has no article roles.
    core: list[int] = []
    ranked: list[int]


class GroupScore(BaseModel):
    group: str
    questions: int
    scored: int
    recall: dict[int, float]
    # Share of questions with at least one expected article in the top k.
    hit_rate: dict[int, float] = {}
    # Recall over core articles only: a supplement to `recall`, not a replacement.
    core_recall: dict[int, float] = {}
    mrr: float | None


class Miss(BaseModel):
    id: str
    group: str
    missing: list[int]
    ranked: list[int]


def _core_recall(rankings: Sequence[Ranking], ks: Sequence[int]) -> dict[int, float]:
    result: dict[int, float] = {}
    for k in ks:
        values = [v for r in rankings if (v := recall_at_k(r.core, r.ranked, k)) is not None]
        if values:
            result[k] = mean(values)
    return result


def _score(group: str, rankings: Sequence[Ranking], ks: Sequence[int]) -> GroupScore:
    scored = [r for r in rankings if r.expected]
    recall: dict[int, float] = {}
    hit_rate: dict[int, float] = {}
    for k in ks if scored else []:
        values = [v for r in scored if (v := recall_at_k(r.expected, r.ranked, k)) is not None]
        recall[k] = mean(values)
        hit_rate[k] = mean(v > 0 for v in values)
    ranks = [v for r in scored if (v := reciprocal_rank(r.expected, r.ranked)) is not None]
    return GroupScore(
        group=group,
        questions=len(rankings),
        scored=len(scored),
        recall=recall,
        hit_rate=hit_rate,
        core_recall=_core_recall(scored, ks),
        mrr=mean(ranks) if ranks else None,
    )


def summarize(rankings: Sequence[Ranking], ks: Sequence[int]) -> list[GroupScore]:
    """One score per group, then one over all questions."""
    groups = sorted({r.group for r in rankings})
    scores = [_score(g, [r for r in rankings if r.group == g], ks) for g in groups]
    return [*scores, _score("all", rankings, ks)]


def misses(rankings: Sequence[Ranking], k: int) -> list[Miss]:
    found: list[Miss] = []
    for r in rankings:
        missing = sorted(set(r.expected) - set(r.ranked[:k]))
        if missing:
            found.append(Miss(id=r.id, group=r.group, missing=missing, ranked=r.ranked[:k]))
    return found
