from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from hotel_management.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    settings.ensure_separate_database_roles()
    database_url = settings.database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set before using the database.")

    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_reset_on_return="rollback",
    )


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


@lru_cache
def get_worker_engine() -> AsyncEngine:
    settings = get_settings()
    settings.ensure_separate_database_roles()
    database_url = settings.worker_database_url
    if not database_url:
        raise RuntimeError("WORKER_DATABASE_URL must be set before using the background worker.")
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_reset_on_return="rollback",
    )


@lru_cache
def get_worker_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_worker_engine(), expire_on_commit=False)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        yield session
