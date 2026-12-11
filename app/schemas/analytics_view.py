"""V3 materialized-view analytics schemas."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class PatternViewRead(BaseModel):
    company_name: str
    item_category: str
    denial_reason_normalized: str
    state: str
    incident_count: int
    distinct_users: int = 0
    total_amount_claimed: Decimal = Decimal("0")
    last_updated: datetime | date | None = None


class CompanyLeaderboardRead(BaseModel):
    company_name: str
    state: str
    incident_count: int
    distinct_users: int
    total_amount_claimed: Decimal = Decimal("0")
    last_updated: datetime | date | None = None


class MaterializedViewRefreshRead(BaseModel):
    mode: str
    views: list[str] = []
    rows_processed: int = 0
    counts: dict[str, int] = {}
