from __future__ import annotations

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import MailCharge, StripeCustomer
from tests.utils import create_case


async def _setup_intent(client, headers) -> dict:
    response = await client.post(
        "/api/v3/payments/setup-intent",
        headers={**headers, "Idempotency-Key": "setup-1"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_setup_intent_creates_stripe_customer(client, auth_headers):
    body = await _setup_intent(client, auth_headers)
    assert body["setup_intent_id"].startswith("seti_stub_")
    assert body["client_secret"].startswith("seti_stub_")
    assert body["stripe_customer_id"].startswith("cus_stub_")

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(StripeCustomer))).scalars().all()
    assert len(rows) == 1
    assert rows[0].stripe_customer_id == body["stripe_customer_id"]


async def test_attach_and_list_payment_methods(client, auth_headers):
    attached = await client.post(
        "/api/v3/payments/payment-methods",
        headers=auth_headers,
        json={"payment_method_id": "pm_card_visa", "set_default": True},
    )
    assert attached.status_code == 201, attached.text
    method = attached.json()
    assert method["brand"] == "visa"
    assert method["last4"] == "4242"
    assert method["is_default"] is True

    listed = await client.get(
        "/api/v3/payments/payment-methods", headers=auth_headers
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 1


async def test_mail_charge_is_idempotent(client, auth_headers):
    await client.post(
        "/api/v3/payments/payment-methods",
        headers=auth_headers,
        json={"payment_method_id": "pm_card_visa"},
    )
    case = await create_case(client, auth_headers)
    payload = {"case_id": case["id"], "amount_cents": 500}
    headers = {**auth_headers, "Idempotency-Key": "charge-1"}

    first = await client.post(
        "/api/v3/payments/mail-charges", headers=headers, json=payload
    )
    assert first.status_code == 201, first.text
    charge = first.json()
    assert charge["status"] == "SUCCEEDED"
    assert charge["amount_cents"] == 500
    assert charge["stripe_payment_intent_id"].startswith("pi_stub_charge_")

    second = await client.post(
        "/api/v3/payments/mail-charges", headers=headers, json=payload
    )
    assert second.status_code == 201, second.text
    assert second.json()["id"] == charge["id"]

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(MailCharge))).scalars().all()
    assert len(rows) == 1

    ledger = await client.get(
        f"/api/v3/cases/{case['id']}/mail-charges", headers=auth_headers
    )
    assert ledger.status_code == 200
    assert len(ledger.json()) == 1


async def test_declined_card_returns_402_and_records_failure(client, auth_headers):
    attached = await client.post(
        "/api/v3/payments/payment-methods",
        headers=auth_headers,
        json={"payment_method_id": "pm_declined_visa"},
    )
    method_id = attached.json()["id"]
    case = await create_case(client, auth_headers)

    response = await client.post(
        "/api/v3/payments/mail-charges",
        headers={**auth_headers, "Idempotency-Key": "charge-declined"},
        json={"case_id": case["id"], "amount_cents": 500, "payment_method_id": method_id},
    )
    assert response.status_code == 402, response.text

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(MailCharge))).scalars().all()
    assert len(rows) == 1
    assert rows[0].status == "FAILED"


async def test_stripe_webhook_updates_charge_and_dedupes(client, auth_headers):
    await client.post(
        "/api/v3/payments/payment-methods",
        headers=auth_headers,
        json={"payment_method_id": "pm_card_visa"},
    )
    case = await create_case(client, auth_headers)
    charged = await client.post(
        "/api/v3/payments/mail-charges",
        headers={**auth_headers, "Idempotency-Key": "charge-webhook"},
        json={"case_id": case["id"], "amount_cents": 500},
    )
    intent_id = charged.json()["stripe_payment_intent_id"]

    event = {
        "id": "evt_v3_1",
        "type": "payment_intent.payment_failed",
        "data": {
            "object": {
                "id": intent_id,
                "last_payment_error": {"message": "insufficient funds"},
            }
        },
    }
    first = await client.post("/api/v3/webhooks/stripe", json=event)
    assert first.status_code == 200, first.text
    assert first.json()["matched"] is True
    assert first.json()["status"] == "FAILED"

    duplicate = await client.post("/api/v3/webhooks/stripe", json=event)
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True

    async with AsyncSessionLocal() as session:
        row = (await session.execute(select(MailCharge))).scalars().one()
    assert row.status == "FAILED"
    assert row.error == "insufficient funds"


async def test_mail_charge_requires_idempotency_key(client, auth_headers):
    case = await create_case(client, auth_headers)
    response = await client.post(
        "/api/v3/payments/mail-charges",
        headers=auth_headers,
        json={"case_id": case["id"], "amount_cents": 500},
    )
    assert response.status_code == 422
