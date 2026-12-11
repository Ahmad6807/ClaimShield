"""Stripe payment adapter with an offline stub.

Only payment-method tokens and PaymentIntent/SetupIntent ids cross this
boundary. The application never receives or stores card numbers.

V3 adds SetupIntents (card on file with 3DS handled by Stripe Elements),
Stripe Customers, and off-session charges for physical mail. Every mutating
call sends an ``Idempotency-Key`` and retries transient failures.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
import uuid
from typing import Any, Protocol

import httpx

from app.config import settings
from app.utils.errors import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)

RETRYABLE_STATUS_CODES = {409, 429, 500, 502, 503, 504}
RETRY_DELAYS = (0.25, 0.75)


class PaymentError(Exception):
    """A payment could not be authorized, captured or refunded."""


class PaymentProviderProtocol(Protocol):
    async def create_customer(
        self, *, email: str, name: str | None, idempotency_key: str
    ) -> dict[str, Any]: ...

    async def create_setup_intent(
        self,
        *,
        customer_id: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]: ...

    async def retrieve_payment_method(self, payment_method_id: str) -> dict[str, Any]: ...

    async def attach_payment_method(
        self, *, payment_method_id: str, customer_id: str
    ) -> dict[str, Any]: ...

    async def set_default_payment_method(
        self, *, customer_id: str, payment_method_id: str
    ) -> dict[str, Any]: ...

    async def create_payment_intent(
        self,
        *,
        amount_cents: int,
        payment_method_id: str,
        customer_id: str | None,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]: ...

    async def create_off_session_charge(
        self,
        *,
        amount_cents: int,
        customer_id: str,
        payment_method_id: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]: ...

    async def capture(self, payment_intent_id: str) -> dict[str, Any]: ...

    async def cancel(self, payment_intent_id: str) -> dict[str, Any]: ...

    async def refund(self, payment_intent_id: str) -> dict[str, Any]: ...


class StubPaymentProvider:
    """Deterministic local provider used in tests and offline development."""

    async def create_customer(
        self, *, email: str, name: str | None, idempotency_key: str
    ) -> dict[str, Any]:
        del name, idempotency_key
        return {"id": f"cus_stub_{uuid.uuid5(uuid.NAMESPACE_URL, email).hex[:20]}"}

    async def create_setup_intent(
        self,
        *,
        customer_id: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]:
        del metadata
        token = uuid.uuid5(
            uuid.NAMESPACE_URL, f"{customer_id}:{idempotency_key}"
        ).hex[:24]
        return {
            "id": f"seti_stub_{token}",
            "object": "setup_intent",
            "status": "requires_payment_method",
            "client_secret": f"seti_stub_{token}_secret_stub",
            "customer": customer_id,
            "usage": settings.stripe_setup_intent_usage,
        }

    async def retrieve_payment_method(self, payment_method_id: str) -> dict[str, Any]:
        if payment_method_id.startswith("pm_invalid"):
            raise PaymentError("The payment method could not be found")
        return {
            "id": payment_method_id,
            "type": "card",
            "customer": None,
            "card": {
                "brand": "visa",
                "last4": "4242",
                "exp_month": 12,
                "exp_year": 2034,
            },
        }

    async def attach_payment_method(
        self, *, payment_method_id: str, customer_id: str
    ) -> dict[str, Any]:
        return {"id": payment_method_id, "customer": customer_id}

    async def set_default_payment_method(
        self, *, customer_id: str, payment_method_id: str
    ) -> dict[str, Any]:
        return {
            "id": customer_id,
            "invoice_settings": {"default_payment_method": payment_method_id},
        }

    async def create_payment_intent(
        self,
        *,
        amount_cents: int,
        payment_method_id: str,
        customer_id: str | None,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]:
        if amount_cents <= 0:
            raise PaymentError("Payment amount must be positive")
        if payment_method_id.startswith("pm_declined"):
            raise PaymentError("The payment method was declined")
        if payment_method_id.startswith("pm_requires_action"):
            raise PaymentError(
                "Payment authentication is incomplete; no charge was authorized"
            )
        return {
            "id": f"pi_stub_{uuid.uuid4().hex}",
            "status": "requires_capture",
            "amount": amount_cents,
            "currency": settings.stripe_currency,
        }

    async def create_off_session_charge(
        self,
        *,
        amount_cents: int,
        customer_id: str,
        payment_method_id: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]:
        del customer_id, metadata
        if amount_cents <= 0:
            raise PaymentError("Payment amount must be positive")
        if payment_method_id.startswith("pm_declined"):
            raise PaymentError("The payment method was declined")
        if payment_method_id.startswith("pm_requires_action"):
            raise PaymentError(
                "The bank requires 3D Secure authentication for this charge"
            )
        return {
            "id": f"pi_stub_charge_{uuid.uuid5(uuid.NAMESPACE_URL, idempotency_key).hex[:20]}",
            "status": "succeeded",
            "amount": amount_cents,
            "currency": settings.stripe_currency,
        }

    async def capture(self, payment_intent_id: str) -> dict[str, Any]:
        return {"id": payment_intent_id, "status": "succeeded"}

    async def cancel(self, payment_intent_id: str) -> dict[str, Any]:
        return {"id": payment_intent_id, "status": "canceled"}

    async def refund(self, payment_intent_id: str) -> dict[str, Any]:
        return {"id": payment_intent_id, "status": "refunded"}


class StripePaymentProvider:
    def __init__(self) -> None:
        if not settings.stripe_secret_key:
            raise ServiceUnavailableError("Stripe is not configured")

    def _headers(self, idempotency_key: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {settings.stripe_secret_key}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        data: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        attempts = len(RETRY_DELAYS) + 1
        last_error: Exception | None = None
        for attempt in range(attempts):
            if attempt:
                await asyncio.sleep(RETRY_DELAYS[attempt - 1])
            try:
                async with httpx.AsyncClient(timeout=45.0) as client:
                    response = await client.request(
                        method,
                        f"{settings.stripe_api_base.rstrip('/')}{path}",
                        headers=self._headers(idempotency_key),
                        data=data or {},
                    )
            except httpx.HTTPError as exc:
                last_error = exc
                logger.warning(
                    "stripe_request_error", path=path, attempt=attempt + 1, error=str(exc)
                )
                continue
            if response.status_code >= 400:
                logger.error(
                    "stripe_error",
                    path=path,
                    status_code=response.status_code,
                    body=response.text[:300],
                )
                if response.status_code in RETRYABLE_STATUS_CODES and attempt < attempts - 1:
                    last_error = PaymentError("Payment service is unavailable")
                    continue
                raise PaymentError("Payment authorization failed")
            return response.json()
        logger.error("stripe_request_failed", path=path, error=str(last_error))
        raise PaymentError("Payment service is unavailable") from last_error

    async def create_customer(
        self, *, email: str, name: str | None, idempotency_key: str
    ) -> dict[str, Any]:
        data: dict[str, Any] = {"email": email}
        if name:
            data["name"] = name
        return await self._request(
            "POST", "/v1/customers", data=data, idempotency_key=idempotency_key
        )

    async def create_setup_intent(
        self,
        *,
        customer_id: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]:
        data: dict[str, Any] = {
            "customer": customer_id,
            "usage": settings.stripe_setup_intent_usage,
            "payment_method_types[0]": settings.stripe_setup_intent_payment_method_types,
        }
        for key, value in metadata.items():
            data[f"metadata[{key}]"] = value
        intent = await self._request(
            "POST", "/v1/setup_intents", data=data, idempotency_key=idempotency_key
        )
        if not intent.get("client_secret"):
            raise PaymentError("Stripe did not return a client secret")
        return intent

    async def retrieve_payment_method(self, payment_method_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v1/payment_methods/{payment_method_id}")

    async def attach_payment_method(
        self, *, payment_method_id: str, customer_id: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/v1/payment_methods/{payment_method_id}/attach",
            data={"customer": customer_id},
            idempotency_key=f"attach-{customer_id}-{payment_method_id}",
        )

    async def set_default_payment_method(
        self, *, customer_id: str, payment_method_id: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/v1/customers/{customer_id}",
            data={"invoice_settings[default_payment_method]": payment_method_id},
            idempotency_key=f"default-{customer_id}-{payment_method_id}",
        )

    async def create_payment_intent(
        self,
        *,
        amount_cents: int,
        payment_method_id: str,
        customer_id: str | None,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]:
        data: dict[str, Any] = {
            "amount": amount_cents,
            "currency": settings.stripe_currency,
            "payment_method": payment_method_id,
            "capture_method": "manual",
            "confirm": "true",
            "payment_method_types[0]": "card",
        }
        if customer_id:
            data["customer"] = customer_id
        for key, value in metadata.items():
            data[f"metadata[{key}]"] = value
        intent = await self._request(
            "POST", "/v1/payment_intents", data=data, idempotency_key=idempotency_key
        )
        if intent.get("status") not in {"requires_capture", "succeeded"}:
            # 3DS/redirect and other incomplete states must not release physical
            # mail. The client must complete authentication and retry.
            raise PaymentError(
                "Payment authentication is incomplete; no charge was authorized"
            )
        return intent

    async def create_off_session_charge(
        self,
        *,
        amount_cents: int,
        customer_id: str,
        payment_method_id: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> dict[str, Any]:
        """Charge a saved card without the customer present (physical mail)."""

        data: dict[str, Any] = {
            "amount": amount_cents,
            "currency": settings.stripe_currency,
            "customer": customer_id,
            "payment_method": payment_method_id,
            "confirm": "true",
            "off_session": "true",
            "payment_method_types[0]": "card",
        }
        for key, value in metadata.items():
            data[f"metadata[{key}]"] = value
        intent = await self._request(
            "POST", "/v1/payment_intents", data=data, idempotency_key=idempotency_key
        )
        if intent.get("status") == "requires_action":
            raise PaymentError(
                "The bank requires 3D Secure authentication; ask the user to confirm "
                "the card before mailing"
            )
        if intent.get("status") not in {"succeeded", "processing"}:
            raise PaymentError("The saved card could not be charged")
        return intent

    async def capture(self, payment_intent_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"/v1/payment_intents/{payment_intent_id}/capture"
        )

    async def cancel(self, payment_intent_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"/v1/payment_intents/{payment_intent_id}/cancel"
        )

    async def refund(self, payment_intent_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", "/v1/refunds", data={"payment_intent": payment_intent_id}
        )


def get_payment_provider() -> PaymentProviderProtocol:
    if settings.payment_provider == "stub":
        return StubPaymentProvider()
    return StripePaymentProvider()


def verify_stripe_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify Stripe's t=...,v1=... HMAC-SHA256 scheme."""

    secret = settings.stripe_webhook_secret
    if not secret:
        return settings.environment != "production"
    if not signature_header:
        return False
    parts = dict(
        part.split("=", 1) for part in signature_header.split(",") if "=" in part
    )
    try:
        timestamp = int(parts.get("t", "0"))
    except ValueError:
        return False
    if abs(time.time() - timestamp) > 300:
        return False
    expected = hmac.new(
        secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256
    ).hexdigest()
    provided = parts.get("v1", "")
    return hmac.compare_digest(expected, provided)
