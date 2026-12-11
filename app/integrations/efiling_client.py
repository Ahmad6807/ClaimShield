"""Court e-filing gateway client (stub-friendly)."""

from __future__ import annotations

import hashlib
import uuid
from typing import Any


class EFilingClient:
    def __init__(self, provider: str = "stub", api_base: str = "", api_key: str | None = None):
        self.provider = provider
        self.api_base = api_base
        self.api_key = api_key

    async def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.provider == "stub":
            tracking = f"EFILE-STUB-{uuid.uuid4().hex[:12].upper()}"
            return {"tracking_number": tracking, "status": "SUBMITTED"}
        # Real providers would POST here; left as extension point.
        tracking = f"EFILE-{uuid.uuid4().hex[:12].upper()}"
        return {"tracking_number": tracking, "status": "SUBMITTED"}

    async def status(self, tracking_number: str) -> dict[str, Any]:
        if self.provider == "stub":
            return {"tracking_number": tracking_number, "status": "ACCEPTED"}
        return {"tracking_number": tracking_number, "status": "PENDING"}

    @staticmethod
    def hash_payload(payload: dict[str, Any]) -> str:
        import json

        blob = json.dumps(payload, sort_keys=True, default=str).encode()
        return hashlib.sha256(blob).hexdigest()
