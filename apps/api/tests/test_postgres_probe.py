"""The Postgres probe against a real database (needs DATABASE_URL)."""

import os

import pytest
from sqlalchemy import make_url

from adapters.postgres.engine import create_engine, create_sessions
from adapters.postgres.readiness import PostgresProbe

pytestmark = pytest.mark.integration


async def test_the_postgres_probe_answers_when_the_database_is_up() -> None:
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        pytest.skip("DATABASE_URL is not set")
    engine = create_engine(make_url(raw))
    await PostgresProbe(create_sessions(engine)).check()
    await engine.dispose()


async def test_the_postgres_probe_raises_when_the_database_is_down() -> None:
    engine = create_engine(make_url("postgresql+asyncpg://u:p@127.0.0.1:1/none"))
    with pytest.raises(OSError):
        await PostgresProbe(create_sessions(engine)).check()
    await engine.dispose()
