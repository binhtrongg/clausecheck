"""Agreement between two graders: raw share and Cohen's kappa."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Agreement:
    items: int
    raw: float
    # None when chance agreement is 1 (both graders used a single, identical label).
    kappa: float | None


def agreement(first: Sequence[str], second: Sequence[str]) -> Agreement:
    if len(first) != len(second) or not first:
        raise ValueError("need two non-empty label lists of the same length")
    items = len(first)
    observed = sum(a == b for a, b in zip(first, second, strict=True)) / items
    left, right = Counter(first), Counter(second)
    chance = sum(left[label] * right[label] for label in left) / items**2
    kappa = None if chance == 1 else (observed - chance) / (1 - chance)
    return Agreement(items=items, raw=observed, kappa=kappa)
