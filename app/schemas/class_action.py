from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.url_validation import validate_external_url


class FlagLeadRequest(BaseModel):
    pattern_id: uuid.UUID | None = None
    total_estimated_users: int = Field(ge=1)
    estimated_damages_cents: int = Field(default=0, ge=0)
    anonymized_payload: dict | None = None
    law_firm_webhook_url: str | None = None

    @field_validator("law_firm_webhook_url")
    @classmethod
    def _check_webhook_url(cls, value: str | None) -> str | None:
        if not value:
            return None
        return validate_external_url(value, field="law_firm_webhook_url")


class LawFirmResponseRequest(BaseModel):
    lead_id: uuid.UUID
    accepted: bool


class ClassActionLeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pattern_id: uuid.UUID | None
    status: str
    total_estimated_users: int
    estimated_damages_cents: int
    referral_fee_pending_cents: int
    created_at: datetime
