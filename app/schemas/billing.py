"""V3 payments and billing schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import MailChargeStatus


class SetupIntentRead(BaseModel):
    setup_intent_id: str
    client_secret: str
    stripe_customer_id: str | None = None
    publishable_key_required: bool = True


class PaymentMethodAttach(BaseModel):
    """The payment-method id Stripe Elements produced after any 3DS step."""

    payment_method_id: str = Field(min_length=3, max_length=255)
    set_default: bool = True


class SavedPaymentMethodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    brand: str | None
    last4: str | None
    is_default: bool
    created_at: datetime

    @property
    def masked(self) -> str:
        if not self.last4:
            return "card"
        return f"{(self.brand or 'card').title()} ending {self.last4}"


class MailChargeRequest(BaseModel):
    case_id: uuid.UUID
    mail_batch_id: uuid.UUID | None = None
    payment_method_id: uuid.UUID | None = None
    amount_cents: int | None = Field(
        default=None,
        ge=1,
        le=100000,
        description="Optional override; the server price is used by default.",
    )


class MailChargeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    mail_batch_id: uuid.UUID | None
    stripe_payment_intent_id: str | None
    amount_cents: int
    currency: str
    status: MailChargeStatus
    error: str | None
    created_at: datetime
