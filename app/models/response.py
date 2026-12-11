"""Company responses and versioned AI analyses."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ResponseStatus, ReviewStatus

JSONType = JSON().with_variant(JSONB, "postgresql")


class CompanyResponse(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "company_responses"

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30), default=ResponseStatus.UPLOADED.value, nullable=False, index=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ResponseAnalysis(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "response_analyses"
    __table_args__ = (
        UniqueConstraint(
            "company_response_id", "version", name="uq_response_analyses_response_version"
        ),
    )

    company_response_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("company_responses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    classification: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_strategy: Mapped[str] = mapped_column(Text, nullable=False)
    counter_letter_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    offer_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    response_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    stall_tactics: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tokens_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(20), default=ReviewStatus.PENDING.value, nullable=False, index=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
