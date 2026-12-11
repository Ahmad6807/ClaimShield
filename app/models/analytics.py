"""Aggregated denial patterns and analytics refresh bookkeeping."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB, "postgresql")


class DenialReasonTaxonomy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "denial_reason_taxonomy"

    canonical_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    display_label: Mapped[str] = mapped_column(String(255), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DenialPattern(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "denial_patterns"
    __table_args__ = (
        UniqueConstraint(
            "company_key",
            "item_category",
            "denial_key",
            "state",
            "window_end",
            name="uq_denial_patterns_company_category_reason_state_window",
        ),
    )

    company_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_display: Mapped[str] = mapped_column(String(255), nullable=False)
    item_category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    denial_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    denial_label: Mapped[str] = mapped_column(String(255), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False, index=True)
    window_start: Mapped[date] = mapped_column(Date, nullable=False)
    window_end: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    incident_count: Mapped[int] = mapped_column(Integer, nullable=False)
    distinct_users: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount_claimed: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    threshold_reached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    class_action_candidate: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )


class AnalyticsRefreshRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "analytics_refresh_runs"

    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rows_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
