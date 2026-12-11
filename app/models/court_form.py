"""Court-form templates, versions, eligibility rules and generated artifacts."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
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
from app.models.enums import CourtFormGenerationStatus, CourtFormReviewStatus

JSONType = JSON().with_variant(JSONB, "postgresql")


class CourtFormTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Identity of one court form (for example, a state's small-claims claim)."""

    __tablename__ = "court_forms"
    __table_args__ = (
        UniqueConstraint(
            "state",
            "county",
            "court_name",
            "form_type",
            name="uq_court_forms_jurisdiction_type",
        ),
    )

    state: Mapped[str] = mapped_column(String(2), nullable=False, index=True)
    county: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    court_name: Mapped[str] = mapped_column(String(255), nullable=False)
    form_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    jurisdiction_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


class CourtFormVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An immutable, versioned PDF template and its AcroField mapping."""

    __tablename__ = "court_form_versions"
    __table_args__ = (
        UniqueConstraint("court_form_id", "version", name="uq_court_form_versions_number"),
    )

    court_form_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("court_forms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    s3_url: Mapped[str] = mapped_column(Text, nullable=False)
    s3_key: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    field_mapping: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    field_schema: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(30), default=CourtFormReviewStatus.DRAFT.value, nullable=False, index=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CourtEligibilityRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Maps a state/ZIP area and claim amount to a court and required forms."""

    __tablename__ = "court_eligibility_rules"

    state: Mapped[str] = mapped_column(String(2), nullable=False, index=True)
    county: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zip_prefixes: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    court_name: Mapped[str] = mapped_column(String(255), nullable=False)
    max_claim_amount: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    required_form_types: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


class GeneratedCourtForm(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One filled court-form artifact for a case."""

    __tablename__ = "generated_court_forms"

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    template_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("court_form_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30), default=CourtFormGenerationStatus.REQUESTED.value, nullable=False, index=True
    )
    s3_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    field_values: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    warnings: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
