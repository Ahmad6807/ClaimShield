"""Seed the legal knowledge base used by retrieval.

Usage:
    python -m scripts.seed_legal_knowledge
    python -m scripts.seed_legal_knowledge --file scripts/data/legal_knowledge.json --replace

Embeddings are generated when OPENAI_API_KEY is configured; otherwise chunks
are stored without vectors and retrieval uses the keyword fallback.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import delete, select

from app.config import settings
from app.database import AsyncSessionLocal, dispose_engine
from app.models.legal_knowledge import LegalKnowledge
from app.services.vector_db_service import embed_text

DEFAULT_FILE = Path(__file__).parent / "data" / "legal_knowledge.json"


async def seed(path: Path, replace: bool) -> None:
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        raise SystemExit(f"No entries found in {path}")

    async with AsyncSessionLocal() as session:
        existing = set(
            (
                await session.execute(select(LegalKnowledge.statute_name))
            ).scalars().all()
        )

        if replace:
            names = [entry["statute_name"] for entry in entries]
            await session.execute(
                delete(LegalKnowledge).where(LegalKnowledge.statute_name.in_(names))
            )
            existing -= set(names)

        inserted = 0
        skipped = 0
        embedded = 0
        for entry in entries:
            name = entry["statute_name"]
            if name in existing:
                skipped += 1
                continue

            embedding = await embed_text(
                f"{name}\n{entry.get('chunk_text', '')}"
            )
            if embedding is not None:
                embedded += 1

            session.add(
                LegalKnowledge(
                    chunk_text=entry["chunk_text"],
                    embedding=embedding,
                    source_document=entry.get("source_document"),
                    statute_name=name,
                    jurisdiction=entry.get("jurisdiction", "US"),
                    category=entry.get("category"),
                )
            )
            existing.add(name)
            inserted += 1

        await session.commit()

    print(
        f"Seeded {inserted} entries ({embedded} embedded, {skipped} skipped) "
        f"from {path}."
    )
    if settings.openai_api_key is None:
        print("OPENAI_API_KEY not set: stored without embeddings (keyword retrieval).")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Seed ClaimShield legal knowledge")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Replace entries with matching statute names",
    )
    args = parser.parse_args()
    try:
        await seed(args.file, args.replace)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
