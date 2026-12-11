"""Lob address-verification and certified-mail adapter.

The stub provider keeps the whole mail workflow testable without sending real
mail. Live mail requires S3 (or another publicly reachable URL) for the PDF and
Lob credentials.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from typing import Any, Protocol

import httpx

from app.config import settings
from app.utils.errors import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class MailProviderError(Exception):
    """Address verification or mail submission failed."""


class MailProviderProtocol(Protocol):
    async def verify_address(self, address: dict[str, Any]) -> dict[str, Any]: ...

    async def create_letter(
        self,
        *,
        to: dict[str, Any],
        from_address: dict[str, Any],
        file_url: str,
        certified: bool,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]: ...


class StubMailProvider:
    async def verify_address(self, address: dict[str, Any]) -> dict[str, Any]:
        zip_code = str(address.get("zip_code") or "").strip()
        if len(zip_code) < 5:
            raise MailProviderError("Address verification failed: invalid ZIP code")
        normalized = {
            "name": str(address.get("name") or "").strip(),
            "line1": str(address.get("line1") or "").strip(),
            "line2": str(address.get("line2") or "").strip(),
            "city": str(address.get("city") or "").strip().title(),
            "state": str(address.get("state") or "").strip().upper(),
            "zip_code": zip_code[:5],
            "country": str(address.get("country") or "US").upper(),
        }
        return {
            "deliverability": "deliverable",
            "provider_address_id": f"adr_stub_{uuid.uuid4().hex[:16]}",
            "normalized": normalized,
        }

    async def create_letter(
        self,
        *,
        to: dict[str, Any],
        from_address: dict[str, Any],
        file_url: str,
        certified: bool,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        return {
            "id": f"ltr_stub_{uuid.uuid4().hex}",
            "tracking_number": f"9400{uuid.uuid4().int % 10**18:018d}",
            "status": "in_transit",
            "expected_delivery_date": None,
        }


class LobMailProvider:
    def __init__(self) -> None:
        if not settings.lob_api_key:
            raise ServiceUnavailableError("Lob is not configured")

    def _auth(self) -> tuple[str, str]:
        return (settings.lob_api_key or "", "")

    async def _request(
        self, method: str, path: str, *, json: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.request(
                    method,
                    f"{settings.lob_api_base.rstrip('/')}{path}",
                    auth=self._auth(),
                    json=json,
                )
        except httpx.HTTPError as exc:
            logger.error("lob_request_failed", path=path, error=str(exc))
            raise MailProviderError("Postal service is unavailable") from exc
        if response.status_code >= 400:
            logger.error(
                "lob_error",
                path=path,
                status_code=response.status_code,
                body=response.text[:300],
            )
            raise MailProviderError("Postal provider rejected the request")
        return response.json()

    async def verify_address(self, address: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "primary_line": address.get("line1"),
            "secondary_line": address.get("line2") or "",
            "city": address.get("city"),
            "state": address.get("state"),
            "zip_code": address.get("zip_code"),
        }
        result = await self._request("POST", "/us_verifications", json=payload)
        deliverability = result.get("deliverability") or "unknown"
        if deliverability not in {"deliverable", "deliverable_missing_secondary"}:
            raise MailProviderError("Address could not be verified as deliverable")
        return {
            "deliverability": deliverability,
            "provider_address_id": result.get("id"),
            "normalized": {
                "name": address.get("name") or "",
                "line1": result.get("primary_line") or address.get("line1"),
                "line2": result.get("secondary_line") or address.get("line2") or "",
                "city": result.get("city") or address.get("city"),
                "state": result.get("state") or address.get("state"),
                "zip_code": result.get("zip_code") or address.get("zip_code"),
                "country": "US",
            },
        }

    async def create_letter(
        self,
        *,
        to: dict[str, Any],
        from_address: dict[str, Any],
        file_url: str,
        certified: bool,
        metadata: dict[str, str],
        idempotency_key: str,
    ) -> dict[str, Any]:
        if not file_url.startswith("https://"):
            raise MailProviderError(
                "Live mail requires a publicly reachable HTTPS PDF (configure S3)"
            )
        payload: dict[str, Any] = {
            "to": to,
            "from": from_address,
            "file": file_url,
            "color": False,
            "double_sided": False,
            "mail_type": "usps_first_class",
            "metadata": metadata,
        }
        if certified:
            payload["extra_service"] = "certified"
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{settings.lob_api_base.rstrip('/')}/letters",
                    auth=self._auth(),
                    json=payload,
                    headers={"Idempotency-Key": idempotency_key},
                )
        except httpx.HTTPError as exc:
            logger.error("lob_letter_failed", error=str(exc))
            raise MailProviderError("Postal service is unavailable") from exc
        if response.status_code >= 400:
            logger.error(
                "lob_letter_rejected",
                status_code=response.status_code,
                body=response.text[:300],
            )
            raise MailProviderError("Postal provider rejected the letter")
        data = response.json()
        return {
            "id": data.get("id"),
            "tracking_number": data.get("tracking_number"),
            "status": "in_transit",
            "expected_delivery_date": data.get("expected_delivery_date"),
        }


def get_mail_provider() -> MailProviderProtocol:
    if settings.mail_provider == "stub":
        return StubMailProvider()
    return LobMailProvider()


def verify_lob_signature(raw_body: bytes, signature: str | None) -> bool:
    secret = settings.lob_webhook_secret
    if not secret:
        return settings.environment != "production"
    if not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    # Lob sends a hex digest. Allow a sha256= prefix for compatibility.
    provided = signature.split("=", 1)[1] if signature.startswith("sha256=") else signature
    return hmac.compare_digest(expected, provided)
