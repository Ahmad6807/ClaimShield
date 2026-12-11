"""AI-generated demand letter model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.case import Case


class GeneratedLetter(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "generated_letters"
    __table_args__ = (
        UniqueConstraint("case_id", "version", name="uq_generated_letters_case_version"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    letter_text: Mapped[str] = mapped_column(Text, nullable=False)
    pdf_s3_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_s3_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tokens_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    citation_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_disclaimer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tone: Mapped[str | None] = mapped_column(String(20), nullable=True)

    case: Mapped["Case"] = relationship(back_populates="letters", lazy="raise")
