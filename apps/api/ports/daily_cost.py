"""DailyCostRepository port: what the whole service spent on a day, across restarts."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class DailyCost:
    usd: float = 0.0
    neurons: float = 0.0


class DailyCostRepository(Protocol):
    async def add(self, day: date, cost: DailyCost) -> DailyCost:
        """Add to the day's total in one atomic step and return the new total."""
        ...

    async def get(self, day: date) -> DailyCost: ...
