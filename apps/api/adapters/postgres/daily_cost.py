"""Daily cost totals in Postgres."""

from datetime import date

from sqlalchemy.dialects.postgresql import insert

from adapters.postgres.engine import Sessions
from adapters.postgres.models import DailyCostRow
from ports.daily_cost import DailyCost


class PostgresDailyCostRepository:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def add(self, day: date, cost: DailyCost) -> DailyCost:
        added = insert(DailyCostRow).values(
            day=day,
            usd=cost.usd,
            neurons=cost.neurons,
            cache_hit_tokens=cost.cache_hit_tokens,
            cache_miss_tokens=cost.cache_miss_tokens,
        )
        statement = added.on_conflict_do_update(
            index_elements=["day"],
            set_={
                "usd": DailyCostRow.usd + cost.usd,
                "neurons": DailyCostRow.neurons + cost.neurons,
                "cache_hit_tokens": DailyCostRow.cache_hit_tokens + cost.cache_hit_tokens,
                "cache_miss_tokens": DailyCostRow.cache_miss_tokens + cost.cache_miss_tokens,
            },
        ).returning(DailyCostRow)
        async with self._sessions.begin() as session:
            total = _cost((await session.execute(statement)).scalar_one())
        return total

    async def get(self, day: date) -> DailyCost:
        async with self._sessions() as session:
            row = await session.get(DailyCostRow, day)
            return _cost(row) if row else DailyCost()


def _cost(row: DailyCostRow) -> DailyCost:
    return DailyCost(row.usd, row.neurons, row.cache_hit_tokens, row.cache_miss_tokens)
