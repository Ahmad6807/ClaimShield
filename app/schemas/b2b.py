from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    billing_tier: str = Field(default="free", max_length=50)


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    billing_tier: str


class OrganizationWithKey(BaseModel):
    organization: OrganizationRead
    api_key: str


class B2BCaseCreate(BaseModel):
    # Mirrors CaseCreate fields; kept loose for B2B callers.
    item_description: str = Field(min_length=1, max_length=1000)
    company_name: str = Field(min_length=1, max_length=255)
    item_category: str | None = None
    item_model: str | None = None
    zip_code: str | None = None
    company_contact_email: str | None = None
    denial_reason: str | None = None
    claim_amount: float | None = None
