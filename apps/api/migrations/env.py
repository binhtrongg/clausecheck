"""Alembic environment: the database comes from the same settings as the API."""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection

from adapters.postgres.engine import create_engine
from adapters.postgres.models import Base
from app.composition.storage import postgres_url
from app.config import Settings


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def _main() -> None:
    engine = create_engine(postgres_url(Settings()))
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


asyncio.run(_main())
