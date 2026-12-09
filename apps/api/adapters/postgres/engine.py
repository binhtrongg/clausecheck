"""Create the engine and sessions shared by the Postgres adapters."""

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

Sessions = async_sessionmaker[AsyncSession]


def database_url(host: str, port: int, user: str, password: str, database: str) -> URL:
    # Built from parts so that special characters in the password need no escaping.
    return URL.create("postgresql+asyncpg", user, password, host, port, database)


def create_engine(url: URL) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True)


def create_sessions(engine: AsyncEngine) -> Sessions:
    return async_sessionmaker(engine, expire_on_commit=False)
