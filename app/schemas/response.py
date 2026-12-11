"""V2 inbound company-response schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ResponseClassification, ResponseStatus, ReviewStatus


class CompanyResponseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    document_id: uuid.UUID
    status: ResponseStatus
    error: str | None
    created_at: datetime
    updated_at: datetime


class ResponseAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_response_id: uuid.UUID
    version: int
    classification: ResponseClassification
    confidence: float
    summary: str
    recommended_strategy: str
    counter_letter_draft: str | None
    offer_amount: Decimal | None
    response_deadline: date | None
    stall_tactics: list[str] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    model_used: str | None
    prompt_version: str | None
    review_status: ReviewStatus
    created_at: datetime
    updated_at: datetime


class ResponseUploadResponse(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    document_id: uuid.UUID
    task_id: str
    status: str


class ReviewRequest(BaseModel):
    status: ReviewStatus
    note: str | None = Field(default=None, max_length=2000)
