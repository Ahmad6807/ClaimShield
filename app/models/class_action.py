"""Class-action lead routing records."""

from __future__ import annotations

import uuid

from sqlalchemy import Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

JSONType = JSON().with_variant(JSONB, "postgresql")


class ClassActionLead(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "class_action_leads"

    pattern_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    law_firm_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="PITCHED", nullable=False, index=True)
    total_estimated_users: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_damages_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    anonymized_payload: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    referral_fee_pending_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    law_firm_webhook_url: Mapped[str | None] = mapped_column(String(500), nullable=True)