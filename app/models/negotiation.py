"""Autonomous email negotiation threads and messages."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB, "postgresql")


class EmailThread(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "email_threads"

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claimshield_email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    current_state: Mapped[str] = mapped_column(String(50), default="AWAITING_REPLY", nullable=False, index=True)
    last_ai_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    guardrails: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    settled_amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)


class EmailMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "email_messages"

    thread_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("email_threads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    sender: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_classification: Mapped[str | None] = mapped_column(String(50), nullable=True)
    requires_user_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
