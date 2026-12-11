"""V3 court-form operations schemas."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class CourtFormUploadRead(BaseModel):
    court_form_id: uuid.UUID
    version_id: uuid.UUID
    version: int
    page_count: int | None
    review_status: str
    field_count: int
    fields: dict[str, dict[str, Any]]


class CourtFormFieldsRead(BaseModel):
    court_form_id: uuid.UUID
    version_id: uuid.UUID
    version: int
    review_status: str
    fields: dict[str, dict[str, Any]]
    mapping: dict[str, Any]


class FieldMappingUpdate(BaseModel):
    version_id: uuid.UUID | None = None
    mapping: dict[str, dict[str, Any]] = Field(
        min_length=1,
        description=(
            "Map each PDF AcroField name to {source, format?, required?, "
            "max_length?}. Sources are listed in the admin docs."
        ),
    )


class VersionVerification(BaseModel):
    version_id: uuid.UUID | None = None


class CourtFormVersionStateRead(BaseModel):
    court_form_id: uuid.UUID
    version_id: uuid.UUID
    version: int
    review_status: str
    mapped_fields: int
    effective_date: date | None = None
