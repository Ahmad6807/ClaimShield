"""V2 analytics schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DenialPatternRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_key: str
    company_display: str
    item_category: str
    denial_key: str
    denial_label: str
    state: str
    window_start: date
    window_end: date
    incident_count: int
    distinct_users: int
    total_amount_claimed: Decimal
    threshold_reached: bool
    class_action_candidate: bool
    last_updated: datetime | None = None


class BadActorRead(BaseModel):
    company_key: str
    company_display: str
    state: str
    item_category: str
    incident_count: int
    distinct_users: int
    total_amount_claimed: Decimal
    denial_reasons: list[str]
    class_action_candidate: bool


class AnalyticsRefreshRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    started_at: datetime
    finished_at: datetime | None
    rows_processed: int
    error: str | None
