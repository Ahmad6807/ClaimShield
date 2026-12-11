"""Purge raw uploaded files older than the retention window.

Usage:
    python scripts/purge_raw_uploads.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import AsyncSessionLocal, dispose_engine
from app.services.retention_service import purge_raw_uploads


async def main() -> None:
    async with AsyncSessionLocal() as session:
        count = await purge_raw_uploads(session)
        print(f"Purged {count} raw upload(s).")


if __name__ == "__main__":
    asyncio.run(main())
    asyncio.run(dispose_engine())
