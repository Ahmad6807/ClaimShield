"""Consumer warranty case model."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CaseStatus

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.generated_letter import GeneratedLetter
    from app.models.user import User


class Case(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "cases"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(50), default=CaseStatus.DRAFT.value, nullable=False, index=True
    )

    item_description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    item_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    item_category: Mapped[str | None] = mapped_column(String(100), nullable=True)

    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # V2: jurisdiction selection and legal-hold protection from retention jobs.
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    legal_hold: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    denial_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    warranty_period_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    claim_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    legal_strategy: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship(back_populates="cases", lazy="raise")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    letters: Mapped[list["GeneratedLetter"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )
