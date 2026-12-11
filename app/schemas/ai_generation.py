"""AI generation schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import LetterTone


class GenerateLetterRequest(BaseModel):
    tone: LetterTone = LetterTone.PROFESSIONAL


class GeneratedLetterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    letter_text: str
    pdf_download_url: str | None = None
    version: int
    model_used: str | None
    tokens_used: int | None
    temperature: float | None
    citation_verified: bool
    has_disclaimer: bool
    tone: str | None
    created_at: datetime
    updated_at: datetime
