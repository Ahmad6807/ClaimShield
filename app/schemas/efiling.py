from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EFilingValidateRequest(BaseModel):
    document_id: uuid.UUID | None = None


class EFilingSubmitRequest(BaseModel):
    submission_id: uuid.UUID


class EFilingSubmissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    document_id: uuid.UUID | None
    provider: str
    status: str
    tracking_number: str | None
    payload_hash: str | None
    pdfa_compliant: bool
    error: str | None
    submitted_at: datetime | None
    created_at: datetime
