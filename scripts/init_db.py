"""Create database tables directly for local development.

Production deployments should use `alembic upgrade head` instead. This helper
exists for quick local bootstrap and tests.
"""

from __future__ import annotations

import asyncio

from app.config import settings
from app.database import Base, build_engine

# Importing the package registers every model on Base.metadata.
import app.models  # noqa: F401,E402


async def main() -> None:
    if settings.is_production:
        raise SystemExit("Refusing to create tables directly in production. Use Alembic.")
    engine = build_engine()
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        print(f"Database schema created at {settings.database_url}.")
        print("For managed environments use: alembic upgrade head")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
