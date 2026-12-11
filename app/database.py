"""Async SQLAlchemy database setup.

PostgreSQL + pgvector is the production target. SQLite is supported for the
test suite, with the vector column falling back to JSON (see models).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _engine_options(url: str) -> dict[str, Any]:
    options: dict[str, Any] = {
        "echo": settings.database_echo,
        "pool_pre_ping": True,
    }
    if url.startswith("sqlite"):
        # SQLite connections are bound to their creating event loop. NullPool
        # keeps the API, tests and eager tasks from sharing them.
        options["poolclass"] = NullPool
    return options


def build_engine(url: str | None = None) -> AsyncEngine:
    """Create an engine for API or worker use.

    Celery tasks build their own short-lived engine per task so pooled
    connections are never reused across ``asyncio.run`` event loops.
    """

    engine = create_async_engine(url or settings.database_url, **_engine_options(url or settings.database_url))

    if engine.dialect.name == "postgresql":

        @event.listens_for(engine.sync_engine, "connect")
        def _register_pgvector(dbapi_connection: Any, _record: Any) -> None:
            # The pgvector image ships with the extension available; this makes
            # a fresh database usable without a separate provisioning step.
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
            finally:
                cursor.close()

    return engine


engine: AsyncEngine = build_engine()
AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine, expire_on_commit=False, autoflush=False
)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


async def dispose_engine() -> None:
    await engine.dispose()
