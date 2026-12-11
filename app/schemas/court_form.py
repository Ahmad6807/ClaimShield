"""V2 court-form schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CourtFormGenerationStatus


class EligibleCourt(BaseModel):
    court_name: str
    state: str
    county: str | None
    max_claim_amount: Decimal | None = None
    required_form_types: list[str] = Field(default_factory=list)
    forms: list["CourtFormSummary"] = Field(default_factory=list)
    notes: str | None = None


class CourtFormSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    state: str
    county: str | None
    court_name: str
    form_type: str
    title: str
    source_url: str | None
    is_active: bool


class CourtFormVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    court_form_id: uuid.UUID
    version: int
    sha256: str
    page_count: int | None
    effective_date: date | None
    review_status: str
    created_at: datetime


class GenerateCourtFormsRequest(BaseModel):
    court_form_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)


class GeneratedCourtFormRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    template_version_id: uuid.UUID
    status: CourtFormGenerationStatus
    warnings: list[str]
    error: str | None
    sha256: str | None
    field_values: dict[str, Any] | None
    download_url: str | None = None
    created_at: datetime
    updated_at: datetime
