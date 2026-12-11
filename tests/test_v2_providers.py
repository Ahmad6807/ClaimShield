from __future__ import annotations

import hashlib
import hmac
import time

import httpx
import pytest
import respx

from app.config import settings
from app.integrations.lob_client import (
    LobMailProvider,
    MailProviderError,
    verify_lob_signature,
)
from app.integrations.stripe_client import (
    PaymentError,
    StripePaymentProvider,
    verify_stripe_signature,
)


@respx.mock
async def test_stripe_payment_intent_lifecycle(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test")
    intent_route = respx.post("https://api.stripe.com/v1/payment_intents").mock(
        return_value=httpx.Response(
            200, json={"id": "pi_123", "status": "requires_capture"}
        )
    )
    respx.post("https://api.stripe.com/v1/payment_intents/pi_123/capture").mock(
        return_value=httpx.Response(200, json={"id": "pi_123", "status": "succeeded"})
    )
    respx.post("https://api.stripe.com/v1/payment_intents/pi_123/cancel").mock(
        return_value=httpx.Response(200, json={"id": "pi_123", "status": "canceled"})
    )
    respx.post("https://api.stripe.com/v1/refunds").mock(
        return_value=httpx.Response(200, json={"id": "re_1", "status": "succeeded"})
    )

    provider = StripePaymentProvider()
    intent = await provider.create_payment_intent(
        amount_cents=1050,
        payment_method_id="pm_card",
        customer_id="cus_1",
        idempotency_key="key-1",
        metadata={"case_id": "case-1"},
    )
    assert intent["id"] == "pi_123"
    request = intent_route.calls[0].request
    assert b"amount=1050" in request.content
    assert b"capture_method=manual" in request.content
    captured = await provider.capture("pi_123")
    assert captured["status"] == "succeeded"
    assert (await provider.cancel("pi_123"))["status"] == "canceled"
    assert (await provider.refund("pi_123"))["status"] == "succeeded"


@respx.mock
async def test_stripe_incomplete_authentication_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test")
    respx.post("https://api.stripe.com/v1/payment_intents").mock(
        return_value=httpx.Response(
            200, json={"id": "pi_3ds", "status": "requires_action"}
        )
    )
    with pytest.raises(PaymentError):
        await StripePaymentProvider().create_payment_intent(
            amount_cents=100,
            payment_method_id="pm_card",
            customer_id=None,
            idempotency_key="key-3ds",
            metadata={},
        )


@respx.mock
async def test_stripe_error_is_wrapped(monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test")
    respx.post("https://api.stripe.com/v1/payment_intents").mock(
        return_value=httpx.Response(402, json={"error": {"message": "declined"}})
    )
    with pytest.raises(PaymentError):
        await StripePaymentProvider().create_payment_intent(
            amount_cents=100,
            payment_method_id="pm_bad",
            customer_id=None,
            idempotency_key="key-2",
            metadata={},
        )


def test_stripe_signature_verification(monkeypatch):
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test")
    body = b'{"id":"evt_1"}'
    timestamp = int(time.time())
    digest = hmac.new(
        b"whsec_test", f"{timestamp}.".encode() + body, hashlib.sha256
    ).hexdigest()
    header = f"t={timestamp},v1={digest}"
    assert verify_stripe_signature(body, header) is True
    assert verify_stripe_signature(body + b"x", header) is False
    assert verify_stripe_signature(body, "t=1,v1=bad") is False


@respx.mock
async def test_lob_address_and_letter(monkeypatch):
    monkeypatch.setattr(settings, "lob_api_key", "test_lob_key")
    monkeypatch.setattr(settings, "lob_api_base", "https://api.lob.com/v1")
    respx.post("https://api.lob.com/v1/us_verifications").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "adr_1",
                "deliverability": "deliverable",
                "primary_line": "123 MAIN ST",
                "secondary_line": "",
                "city": "LOS ANGELES",
                "state": "CA",
                "zip_code": "90001",
            },
        )
    )
    letter_route = respx.post("https://api.lob.com/v1/letters").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "ltr_1",
                "tracking_number": "9400111899223856928498",
                "expected_delivery_date": "2026-12-10",
            },
        )
    )
    provider = LobMailProvider()
    verified = await provider.verify_address(
        {
            "name": "Alice",
            "line1": "123 Main St",
            "city": "Los Angeles",
            "state": "CA",
            "zip_code": "90001",
        }
    )
    assert verified["deliverability"] == "deliverable"
    assert verified["normalized"]["line1"] == "123 MAIN ST"

    result = await provider.create_letter(
        to=verified["normalized"],
        from_address=verified["normalized"],
        file_url="https://files.example/letter.pdf",
        certified=True,
        metadata={"batch_id": "b1"},
        idempotency_key="mail-1",
    )
    assert result["id"] == "ltr_1"
    assert result["tracking_number"].startswith("9400")
    assert letter_route.called
    assert b'"extra_service":"certified"' in letter_route.calls[0].request.content


@respx.mock
async def test_lob_rejects_undeliverable_address(monkeypatch):
    monkeypatch.setattr(settings, "lob_api_key", "test_lob_key")
    respx.post("https://api.lob.com/v1/us_verifications").mock(
        return_value=httpx.Response(
            200, json={"deliverability": "undeliverable", "id": "adr_bad"}
        )
    )
    with pytest.raises(MailProviderError):
        await LobMailProvider().verify_address(
            {
                "name": "Alice",
                "line1": "Nowhere",
                "city": "Los Angeles",
                "state": "CA",
                "zip_code": "90001",
            }
        )


def test_lob_signature_verification(monkeypatch):
    monkeypatch.setattr(settings, "lob_webhook_secret", "lob_secret")
    body = b'{"event_id":"evt_1"}'
    digest = hmac.new(b"lob_secret", body, hashlib.sha256).hexdigest()
    assert verify_lob_signature(body, digest) is True
    assert verify_lob_signature(body, "wrong") is False
