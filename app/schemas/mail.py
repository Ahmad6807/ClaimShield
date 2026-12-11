"""V2 address, payment and physical-mail schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    AddressKind,
    AddressVerificationStatus,
    MailStatus,
    PaymentStatus,
)


class AddressCreate(BaseModel):
    kind: AddressKind = AddressKind.RETURN
    name: str = Field(min_length=1, max_length=255)
    line1: str = Field(min_length=1, max_length=255)
    line2: str | None = Field(default=None, max_length=255)
    city: str = Field(min_length=1, max_length=120)
    state: str = Field(min_length=2, max_length=2)
    zip_code: str = Field(min_length=5, max_length=20)
    country: str = Field(default="US", min_length=2, max_length=2)
    is_default: bool = False

    @field_validator("state", "country")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()


class AddressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: AddressKind
    name: str
    line1: str
    line2: str | None
    city: str
    state: str
    zip_code: str
    country: str
    verification_status: AddressVerificationStatus
    verified_address: dict[str, Any] | None
    is_default: bool
    created_at: datetime

    @property
    def formatted(self) -> str:
        parts = [self.line1, self.line2, f"{self.city}, {self.state} {self.zip_code}"]
        return "\n".join(part for part in parts if part)


class PaymentMethodCreate(BaseModel):
    provider_payment_method_id: str = Field(min_length=3, max_length=255)
    provider_customer_id: str | None = Field(default=None, max_length=255)
    brand: str | None = Field(default=None, max_length=40)
    last4: str | None = Field(default=None, min_length=4, max_length=4)
    is_default: bool = True


class PaymentMethodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    brand: str | None
    last4: str | None
    is_default: bool
    created_at: datetime


class MailQuoteRequest(BaseModel):
    artifact_type: str = Field(pattern="^(DEMAND_LETTER|COURT_FORM)$")
    artifact_id: uuid.UUID


class MailQuoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    artifact_type: str
    artifact_id: uuid.UUID
    page_count: int
    provider_cost_cents: int
    service_fee_cents: int
    total_cents: int
    expires_at: datetime
    created_at: datetime


class MailRequest(BaseModel):
    quote_id: uuid.UUID
    payment_method_id: uuid.UUID
    recipient_address_id: uuid.UUID
    return_address_id: uuid.UUID
    certified: bool = True
    consent: bool = Field(
        description="User confirms the verified addresses, price and physical-mail consent."
    )


class MailBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    quote_id: uuid.UUID
    artifact_type: str
    artifact_id: uuid.UUID
    payment_status: PaymentStatus
    provider: str
    lob_id: str | None
    tracking_number: str | None
    status: MailStatus
    certified: bool
    cost_cents: int
    recipient_address: dict[str, Any]
    return_address: dict[str, Any]
    error: str | None
    submitted_at: datetime | None
    delivered_at: datetime | None
    returned_at: datetime | None
    created_at: datetime


class MailTaskAccepted(BaseModel):
    task_id: str
    batch_id: uuid.UUID
    status: str = "PENDING"
