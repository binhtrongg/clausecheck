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
        added = insert(DailyCostRow).values(day=day, usd=cost.usd, neurons=cost.neurons)
        statement = added.on_conflict_do_update(
            index_elements=["day"],
            set_={
                "usd": DailyCostRow.usd + cost.usd,
                "neurons": DailyCostRow.neurons + cost.neurons,
            },
        ).returning(DailyCostRow.usd, DailyCostRow.neurons)
        async with self._sessions.begin() as session:
            usd, neurons = (await session.execute(statement)).one()
        return DailyCost(usd, neurons)

    async def get(self, day: date) -> DailyCost:
        async with self._sessions() as session:
            row = await session.get(DailyCostRow, day)
            return DailyCost(row.usd, row.neurons) if row else DailyCost()
