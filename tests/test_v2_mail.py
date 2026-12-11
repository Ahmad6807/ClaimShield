from __future__ import annotations

from app.config import settings
from tests.utils import setup_sent_case


async def _address(
    client, headers, *, name: str, line1: str, kind: str = "RETURN"
) -> str:
    response = await client.post(
        "/api/v2/addresses",
        headers=headers,
        json={
            "kind": kind,
            "name": name,
            "line1": line1,
            "city": "Los Angeles",
            "state": "CA",
            "zip_code": "90001",
            "is_default": True,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["verification_status"] == "VERIFIED"
    return response.json()["id"]


async def _payment_method(client, headers, token: str = "pm_test_visa") -> str:
    response = await client.post(
        "/api/v2/payment-methods",
        headers=headers,
        json={
            "provider_payment_method_id": token,
            "brand": "visa",
            "last4": "4242",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_certified_mail_quote_submission_tracking_and_idempotency(
    client, auth_headers
):
    case_id = await setup_sent_case(client, auth_headers)
    letter = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
    )
    letter_id = letter.json()["id"]

    recipient = await _address(
        client,
        auth_headers,
        name="Acme Appliances",
        line1="123 Main Street",
        kind="RECIPIENT",
    )
    sender = await _address(
        client, auth_headers, name="Alice Example", line1="456 Oak Avenue"
    )
    method = await _payment_method(client, auth_headers)

    quote = await client.post(
        f"/api/v2/cases/{case_id}/mail/quote",
        headers=auth_headers,
        json={"artifact_type": "DEMAND_LETTER", "artifact_id": letter_id},
    )
    assert quote.status_code == 201, quote.text
    quote_body = quote.json()
    assert quote_body["total_cents"] > 0
    assert quote_body["page_count"] >= 1

    headers = {**auth_headers, "Idempotency-Key": "mail-test-key-1"}
    payload = {
        "quote_id": quote_body["id"],
        "payment_method_id": method,
        "recipient_address_id": recipient,
        "return_address_id": sender,
        "certified": True,
        "consent": True,
    }
    requested = await client.post(
        f"/api/v2/cases/{case_id}/mail", headers=headers, json=payload
    )
    assert requested.status_code == 202, requested.text
    batch_id = requested.json()["batch_id"]

    tracking = await client.get(
        f"/api/v2/cases/{case_id}/mail/{batch_id}/tracking", headers=auth_headers
    )
    assert tracking.status_code == 200, tracking.text
    batch = tracking.json()
    assert batch["status"] == "SUBMITTED"
    assert batch["payment_status"] == "CAPTURED"
    assert batch["tracking_number"].startswith("9400")
    assert batch["lob_id"].startswith("ltr_stub_")

    duplicate = await client.post(
        f"/api/v2/cases/{case_id}/mail", headers=headers, json=payload
    )
    assert duplicate.status_code == 202
    assert duplicate.json()["batch_id"] == batch_id

    webhook = await client.post(
        "/api/v2/webhooks/lob",
        json={
            "event_id": "evt_lob_1",
            "event_type": "letter.delivered",
            "body": {
                "id": batch["lob_id"],
                "tracking_number": batch["tracking_number"],
            },
        },
    )
    assert webhook.status_code == 200, webhook.text
    assert webhook.json()["matched"] is True
    assert webhook.json()["status"] == "DELIVERED"

    replay = await client.post(
        "/api/v2/webhooks/lob",
        json={
            "event_id": "evt_lob_1",
            "event_type": "letter.delivered",
            "body": {"id": batch["lob_id"]},
        },
    )
    assert replay.status_code == 200
    assert replay.json()["matched"] is False

    delivered = await client.get(
        f"/api/v2/cases/{case_id}/mail/{batch_id}/tracking", headers=auth_headers
    )
    assert delivered.json()["status"] == "DELIVERED"
    assert delivered.json()["delivered_at"] is not None


async def test_declined_payment_does_not_create_mail(client, auth_headers):
    case_id = await setup_sent_case(client, auth_headers)
    letter = (
        await client.get(
            f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
        )
    ).json()
    recipient = await _address(
        client, auth_headers, name="Acme", line1="123 Main Street"
    )
    sender = await _address(
        client, auth_headers, name="Alice", line1="456 Oak Avenue"
    )
    method = await _payment_method(client, auth_headers, token="pm_declined_card")
    quote = (
        await client.post(
            f"/api/v2/cases/{case_id}/mail/quote",
            headers=auth_headers,
            json={"artifact_type": "DEMAND_LETTER", "artifact_id": letter["id"]},
        )
    ).json()

    request = await client.post(
        f"/api/v2/cases/{case_id}/mail",
        headers={**auth_headers, "Idempotency-Key": "declined-key"},
        json={
            "quote_id": quote["id"],
            "payment_method_id": method,
            "recipient_address_id": recipient,
            "return_address_id": sender,
            "certified": True,
            "consent": True,
        },
    )
    assert request.status_code == 402, request.text
    batches = await client.get(
        f"/api/v2/cases/{case_id}/mail", headers=auth_headers
    )
    assert batches.json() == []


async def test_v2_webhooks_reject_invalid_signatures(client, monkeypatch):
    monkeypatch.setattr(settings, "lob_webhook_secret", "lob-secret")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "stripe-secret")
    lob = await client.post(
        "/api/v2/webhooks/lob",
        json={"event_id": "evt_bad"},
        headers={"Lob-Signature": "wrong"},
    )
    assert lob.status_code == 401
    stripe = await client.post(
        "/api/v2/webhooks/stripe",
        json={"id": "evt_bad"},
        headers={"Stripe-Signature": "t=1,v1=wrong"},
    )
    assert stripe.status_code == 401


async def test_mail_requires_consent_idempotency_and_verified_addresses(
    client, auth_headers
):
    case_id = await setup_sent_case(client, auth_headers)
    letter = (
        await client.get(
            f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
        )
    ).json()
    recipient = await _address(
        client, auth_headers, name="Acme", line1="123 Main Street"
    )
    sender = await _address(
        client, auth_headers, name="Alice", line1="456 Oak Avenue"
    )
    method = await _payment_method(client, auth_headers)
    quote = (
        await client.post(
            f"/api/v2/cases/{case_id}/mail/quote",
            headers=auth_headers,
            json={"artifact_type": "DEMAND_LETTER", "artifact_id": letter["id"]},
        )
    ).json()
    base = {
        "quote_id": quote["id"],
        "payment_method_id": method,
        "recipient_address_id": recipient,
        "return_address_id": sender,
        "certified": True,
        "consent": True,
    }

    no_key = await client.post(
        f"/api/v2/cases/{case_id}/mail", headers=auth_headers, json=base
    )
    assert no_key.status_code == 422

    no_consent = await client.post(
        f"/api/v2/cases/{case_id}/mail",
        headers={**auth_headers, "Idempotency-Key": "no-consent"},
        json={**base, "consent": False},
    )
    assert no_consent.status_code == 422
