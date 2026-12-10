"""DailyCostRepository port: what the whole service spent on a day, across restarts."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol, Self

from ports.usage_meter import RunUsage


@dataclass(frozen=True)
class DailyCost:
    usd: float = 0.0
    neurons: float = 0.0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0

    @classmethod
    def of(cls, usage: RunUsage) -> Self:
        return cls(usage.cost_usd, usage.neurons, usage.cache_hit_tokens, usage.cache_miss_tokens)


class DailyCostRepository(Protocol):
    async def add(self, day: date, cost: DailyCost) -> DailyCost:
        """Add to the day's total in one atomic step and return the new total."""
        ...

    async def get(self, day: date) -> DailyCost: ...
