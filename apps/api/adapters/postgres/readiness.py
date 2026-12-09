"""Is Postgres answering?"""

from sqlalchemy import text

from adapters.postgres.engine import Sessions


class PostgresProbe:
    name = "postgres"

    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    async def check(self) -> None:
        async with self._sessions() as session:
            await session.execute(text("SELECT 1"))
