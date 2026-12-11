"""Task-local database sessions.

Celery prefork workers execute many tasks per process. Each task gets a fresh
engine/session and disposes of it inside the same event loop, avoiding async
connections being reused across different loops.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database import build_engine

T = TypeVar("T")


async def _with_session(work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    engine = build_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            return await work(session)
    finally:
        await engine.dispose()


def run_task(work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    return asyncio.run(_with_session(work))
