"""Case schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import CaseStatus
from app.schemas.document import DocumentRead


class CaseCreate(BaseModel):
    item_description: str = Field(min_length=1, max_length=1000)
    company_name: str = Field(min_length=1, max_length=255)
    item_category: str | None = Field(default=None, max_length=100)
    item_model: str | None = Field(default=None, max_length=255)
    zip_code: str | None = Field(default=None, max_length=20)
    company_contact_email: EmailStr | None = None
    denial_reason: str | None = Field(default=None, max_length=5000)
    purchase_date: date | None = None
    purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    warranty_period_days: int | None = Field(default=None, ge=0)
    claim_amount: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)


class CaseUpdate(BaseModel):
    item_description: str | None = Field(default=None, min_length=1, max_length=1000)
    item_category: str | None = Field(default=None, max_length=100)
    item_model: str | None = Field(default=None, max_length=255)
    zip_code: str | None = Field(default=None, max_length=20)
    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    company_contact_email: EmailStr | None = None
    denial_reason: str | None = Field(default=None, max_length=5000)
    purchase_date: date | None = None
    purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    warranty_period_days: int | None = Field(default=None, ge=0)
    claim_amount: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)


class CaseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: CaseStatus
    item_description: str | None
    item_model: str | None
    item_category: str | None
    company_name: str | None
    zip_code: str | None = None
    claim_amount: Decimal | None
    legal_hold: bool = False
    created_at: datetime
    updated_at: datetime


class CaseDetail(CaseSummary):
    user_id: uuid.UUID
    company_contact_email: str | None
    denial_reason: str | None
    purchase_date: date | None
    purchase_price: Decimal | None
    warranty_period_days: int | None
    legal_strategy: str | None
    documents: list[DocumentRead] = Field(default_factory=list)


class CaseTransitionRequest(BaseModel):
    status: CaseStatus
    note: str | None = Field(default=None, max_length=1000)


class CaseTransitionResponse(BaseModel):
    id: uuid.UUID
    status: CaseStatus
    updated_at: datetime
