"""Court e-filing gateway client (stub-friendly)."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

import httpx

from app.utils.errors import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class EFilingClient:
    def __init__(self, provider: str = "stub", api_base: str = "", api_key: str | None = None):
        self.provider = provider
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key

    def _ensure_configured(self) -> None:
        if not self.api_base or not self.api_key:
            raise ServiceUnavailableError("E-filing provider is not configured")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.provider == "stub":
            tracking = f"EFILE-STUB-{uuid.uuid4().hex[:12].upper()}"
            return {"tracking_number": tracking, "status": "SUBMITTED"}

        self._ensure_configured()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.api_base}/submissions",
                    json=payload,
                    headers=self._headers(),
                )
        except httpx.HTTPError as exc:
            logger.error("efiling_request_failed", error=str(exc))
            raise ServiceUnavailableError("E-filing service is unavailable") from exc

        if response.status_code >= 400:
            logger.error(
                "efiling_error",
                status_code=response.status_code,
                body=response.text[:300],
            )
            raise ServiceUnavailableError("E-filing submission failed")
        data = response.json()
        tracking = (
            data.get("tracking_number")
            or data.get("id")
            or f"EFILE-{uuid.uuid4().hex[:12].upper()}"
        )
        return {
            "tracking_number": str(tracking),
            "status": str(data.get("status") or "SUBMITTED"),
        }

    async def status(self, tracking_number: str) -> dict[str, Any]:
        if self.provider == "stub":
            return {"tracking_number": tracking_number, "status": "ACCEPTED"}

        self._ensure_configured()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    f"{self.api_base}/submissions/{tracking_number}",
                    headers=self._headers(),
                )
        except httpx.HTTPError as exc:
            logger.error("efiling_status_failed", error=str(exc))
            raise ServiceUnavailableError("E-filing service is unavailable") from exc

        if response.status_code >= 400:
            logger.error(
                "efiling_status_error",
                status_code=response.status_code,
                body=response.text[:300],
            )
            raise ServiceUnavailableError("E-filing status check failed")
        data = response.json()
        return {
            "tracking_number": tracking_number,
            "status": str(data.get("status") or "PENDING"),
        }

    @staticmethod
    def hash_payload(payload: dict[str, Any]) -> str:
        blob = json.dumps(payload, sort_keys=True, default=str).encode()
        return hashlib.sha256(blob).hexdigest()
