"""The two sets of repositories every repository contract test runs against."""

import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import make_url

from adapters.postgres.engine import create_engine
from adapters.postgres.models import Base
from app.composition.storage import Repositories, build_repositories
from app.config import Settings


def _refuse_unless_disposable(database: str | None) -> None:
    """These tests drop every table, so they only run where the person said that is fine."""
    if os.environ.get("ALLOW_DB_WIPE") != "1" or "test" not in (database or ""):
        pytest.fail(
            "the repository contract tests drop all tables: use a throwaway database whose "
            "name contains 'test' and set ALLOW_DB_WIPE=1"
        )


async def _postgres() -> AsyncIterator[Repositories]:
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        pytest.skip("DATABASE_URL is not set")
    url = make_url(raw)
    _refuse_unless_disposable(url.database)
    engine = create_engine(url)
    # A throwaway database: every test starts from empty tables.
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()
    settings = Settings.model_validate(
        {
            "storage": "postgres",
            "postgres_host": url.host,
            "postgres_port": url.port,
            "POSTGRES_USER": url.username,
            "POSTGRES_PASSWORD": url.password,
            "POSTGRES_DB": url.database,
        }
    )
    repositories = build_repositories(settings)
    yield repositories
    await repositories.close()


@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.integration)])
async def repositories(request: pytest.FixtureRequest) -> AsyncIterator[Repositories]:
    if request.param == "memory":
        yield build_repositories(Settings())
        return
    async for built in _postgres():
        yield built
