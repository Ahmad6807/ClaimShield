from __future__ import annotations

import ipaddress
import uuid
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("law_firm_webhook_url must be an http(s) URL")
        host = (parsed.hostname or "").lower()
        if host in {"localhost", "::1", "0.0.0.0"} or host.endswith(".local"):
            raise ValueError("law_firm_webhook_url must not point to a local host")
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
        ):
            raise ValueError("law_firm_webhook_url must not point to a private address")
        return value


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
