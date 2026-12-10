"""In-memory daily cost totals."""

from datetime import date

from ports.daily_cost import DailyCost


class InMemoryDailyCostRepository:
    def __init__(self) -> None:
        self._totals: dict[date, DailyCost] = {}

    async def add(self, day: date, cost: DailyCost) -> DailyCost:
        before = await self.get(day)
        total = DailyCost(
            before.usd + cost.usd,
            before.neurons + cost.neurons,
            before.cache_hit_tokens + cost.cache_hit_tokens,
            before.cache_miss_tokens + cost.cache_miss_tokens,
        )
        self._totals[day] = total
        return total

    async def get(self, day: date) -> DailyCost:
        return self._totals.get(day, DailyCost())
