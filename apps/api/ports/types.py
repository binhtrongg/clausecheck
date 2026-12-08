"""Data types shared across ports."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scored:
    """A search hit: an identifier and a score (higher is better)."""

    id: str
    score: float
