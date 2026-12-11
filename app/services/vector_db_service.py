"""Retrieval over the legal knowledge base.

PostgreSQL uses pgvector cosine distance when embeddings are available.
Everywhere else (tests, SQLite, providers without embeddings) we fall back to
transparent keyword ranking, so RAG still works without external API calls.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.integrations.llm import LLMError
from app.integrations.openai_client import OpenAIClient
from app.models.legal_knowledge import LegalKnowledge
from app.utils.logger import get_logger

logger = get_logger(__name__)

STOPWORDS = {
    "this",
    "that",
    "with",
    "from",
    "have",
    "been",
    "were",
    "will",
    "your",
    "their",
    "claim",
    "case",
    "letter",
    "consumer",
    "warranty",
}

CATEGORY_HINTS: dict[str, set[str]] = {
    "electronics": {"WARRANTY", "CONSUMER_PROTECTION"},
    "appliance": {"WARRANTY", "CONSUMER_PROTECTION"},
    "appliances": {"WARRANTY", "CONSUMER_PROTECTION"},
    "vehicle": {"WARRANTY", "LEMON_LAW", "CONSUMER_PROTECTION"},
    "vehicles": {"WARRANTY", "LEMON_LAW", "CONSUMER_PROTECTION"},
    "automotive": {"WARRANTY", "LEMON_LAW", "CONSUMER_PROTECTION"},
    "furniture": {"WARRANTY", "CONSUMER_PROTECTION"},
}


async def embed_text(text: str) -> list[float] | None:
    if not settings.openai_api_key:
        return None
    try:
        return await OpenAIClient().embed(text[:8000])
    except LLMError as exc:
        logger.warning("embedding_failed", error=str(exc))
        return None


def _terms(text: str) -> set[str]:
    return {
        word
        for word in re.findall(r"[a-z]{4,}", text.lower())
        if word not in STOPWORDS
    }


def _candidate_categories(item_category: str | None) -> set[str]:
    if not item_category:
        return {"WARRANTY", "CONSUMER_PROTECTION", "SMALL_CLAIMS"}
    return CATEGORY_HINTS.get(
        item_category.lower(),
        {"WARRANTY", "CONSUMER_PROTECTION", "SMALL_CLAIMS"},
    )


async def retrieve_relevant_knowledge(
    session: AsyncSession,
    *,
    query_text: str,
    jurisdiction: str | None,
    item_category: str | None,
    limit: int | None = None,
) -> list[LegalKnowledge]:
    limit = limit or settings.rag_top_k
    jurisdictions = ["US"]
    if jurisdiction and jurisdiction.upper() not in {"US", "USA"}:
        jurisdictions.append(jurisdiction.upper())

    base_conditions = [LegalKnowledge.jurisdiction.in_(jurisdictions)]
    embedding = await embed_text(query_text)

    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else ""

    if embedding is not None and dialect == "postgresql":
        try:
            rows = await session.execute(
                select(LegalKnowledge)
                .where(*base_conditions, LegalKnowledge.embedding.is_not(None))
                .order_by(LegalKnowledge.embedding.cosine_distance(embedding))
                .limit(limit)
            )
            found = list(rows.scalars().all())
            if found:
                return found
        except Exception as exc:  # pragma: no cover - depends on pgvector
            logger.warning("pgvector_search_failed", error=str(exc))

    rows = await session.execute(
        select(LegalKnowledge)
        .where(*base_conditions)
        .order_by(LegalKnowledge.created_at.asc())
        .limit(150)
    )
    candidates = list(rows.scalars().all())
    if not candidates:
        return []

    query_terms = _terms(query_text)
    categories = _candidate_categories(item_category)

    def score(item: LegalKnowledge) -> float:
        haystack = f"{item.statute_name or ''} {item.chunk_text}".lower()
        value = float(sum(1 for term in query_terms if term in haystack))
        if (item.category or "").upper() in categories:
            value += 2.5
        return value

    candidates.sort(key=score, reverse=True)
    return candidates[:limit]
