from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Guardrails(BaseModel):
    min_accept_pct: float = Field(default=0.8, ge=0.0, le=1.0)
    max_concession_pct: float = Field(default=0.15, ge=0.0, le=1.0)


class NegotiationStartRequest(BaseModel):
    guardrails: Guardrails | None = None


class EmailThreadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    claimshield_email: str
    current_state: str
    last_ai_action: str | None
    guardrails: dict | None
    created_at: datetime
    updated_at: datetime


class EmailMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    thread_id: uuid.UUID
    direction: str
    sender: str | None
    subject: str | None
    body_text: str | None
    ai_classification: str | None
    requires_user_approval: bool
    ai_draft: str | None
    created_at: datetime


class NegotiationApproveRequest(BaseModel):
    message_id: uuid.UUID


class SesInboundPayload(BaseModel):
    # Accepts a loosely shaped inbound email payload.
    messageId: str | None = None
    from_: str | None = Field(default=None, alias="from")
    subject: str | None = None
    text: str | None = None
    to: str | None = None

    model_config = ConfigDict(populate_by_name=True)
