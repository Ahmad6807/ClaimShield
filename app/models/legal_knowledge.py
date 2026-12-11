"""Legal knowledge chunks used for retrieval-augmented generation."""

from __future__ import annotations

from sqlalchemy import JSON, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector

from app.config import settings
from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class LegalKnowledge(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "legal_knowledge"
    __table_args__ = (
        # V3: HNSW replaces IVFFlat. It keeps recall high while the corpus
        # grows and does not need a training pass after every insert.
        Index(
            "ix_legal_knowledge_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(settings.embedding_dimensions).with_variant(JSON(), "sqlite"),
        nullable=True,
    )

    source_document: Mapped[str | None] = mapped_column(String(255), nullable=True)
    statute_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
