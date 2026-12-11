"""Document schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import DocumentType


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    document_type: DocumentType
    file_name: str | None
    file_size: int | None
    mime_type: str | None
    sha256: str | None
    extracted_text: str | None
    ocr_confidence: float | None
    ocr_provider: str | None
    is_processed: bool
    processing_error: str | None
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    document_type: DocumentType
    task_id: str
    status: str
