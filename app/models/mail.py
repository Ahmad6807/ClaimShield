"""Addresses, saved payment methods, mail quotes/batches and webhook receipts."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    AddressVerificationStatus,
    MailStatus,
    PaymentStatus,
)

JSONType = JSON().with_variant(JSONB, "postgresql")


class UserAddress(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "user_addresses"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(20), default="RETURN", nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    line1: Mapped[str] = mapped_column(String(255), nullable=False)
    line2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    zip_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(2), default="US", nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(20),
        default=AddressVerificationStatus.PENDING.value,
        nullable=False,
        index=True,
    )
    provider_address_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    verified_address: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PaymentMethod(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A saved provider token. Card data never enters this application."""

    __tablename__ = "payment_methods"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "provider_payment_method_id",
            name="uq_payment_methods_user_provider_token",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_payment_method_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class MailQuote(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "mail_quotes"

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    artifact_type: Mapped[str] = mapped_column(String(30), nullable=False)
    artifact_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    provider_cost_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    service_fee_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MailBatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "mail_batches"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_mail_batches_idempotency_key"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quote_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("mail_quotes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    artifact_type: Mapped[str] = mapped_column(String(30), nullable=False)
    artifact_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    payment_method_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payment_methods.id", ondelete="SET NULL"), nullable=True
    )
    payment_intent_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    payment_status: Mapped[str] = mapped_column(
        String(20), default=PaymentStatus.FAILED.value, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    lob_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    tracking_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default=MailStatus.PAYMENT_AUTHORIZED.value, nullable=False, index=True
    )
    certified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cost_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    recipient_address: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    return_address: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookEvent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Idempotency ledger for provider callbacks."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "provider_event_id", name="uq_webhook_events_provider_event"),
    )

    provider: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    provider_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="RECEIVED", nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
