from __future__ import annotations

import hashlib
import hmac
import json

from app.config import settings
from app.api.v4.webhooks import verify_law_firm_signature
from tests.utils import promote_admin

SECRET = "test-webhook-secret-that-is-long-enough"


def _sign(raw: bytes) -> str:
    return hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()


async def _create_lead(client, auth_headers) -> str:
    await promote_admin("alice@example.com")
    flag = await client.post(
        "/api/v4/class-actions/leads",
        headers=auth_headers,
        json={"total_estimated_users": 10, "estimated_damages_cents": 1000},
    )
    assert flag.status_code == 201, flag.text
    return flag.json()["id"]


async def test_flag_and_law_firm_response(client, auth_headers):
    await promote_admin("alice@example.com")
    # flag lead
    flag = await client.post(
        "/api/v4/class-actions/leads",
        headers=auth_headers,
        json={"total_estimated_users": 150, "estimated_damages_cents": 7500000},
    )
    assert flag.status_code == 201, flag.text
    lead_id = flag.json()["id"]
    assert flag.json()["status"] == "PITCHED"

    # law firm accepts via webhook
    resp = await client.post(
        "/api/v4/webhooks/law-firm-lead-response",
        json={"lead_id": lead_id, "accepted": True},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["lead_status"] == "OPT_IN_SENT"


async def test_law_firm_webhook_signature_and_validation(client, auth_headers):
    lead_id = await _create_lead(client, auth_headers)
    raw = json.dumps({"lead_id": lead_id, "accepted": False}).encode()

    # Bad signature is rejected.
    bad = await client.post(
        "/api/v4/webhooks/law-firm-lead-response",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": "not-a-valid-signature",
        },
    )
    assert bad.status_code == 401, bad.text

    # Valid signature is accepted.
    good = await client.post(
        "/api/v4/webhooks/law-firm-lead-response",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": _sign(raw),
        },
    )
    assert good.status_code == 200, good.text
    assert good.json()["lead_status"] == "REJECTED"

    # accepted must be a real boolean.
    not_bool = await client.post(
        "/api/v4/webhooks/law-firm-lead-response",
        json={"lead_id": lead_id, "accepted": "yes"},
    )
    assert not_bool.status_code == 422, not_bool.text

    # lead_id must be a UUID.
    bad_lead = await client.post(
        "/api/v4/webhooks/law-firm-lead-response",
        json={"lead_id": "not-a-uuid", "accepted": True},
    )
    assert bad_lead.status_code == 422, bad_lead.text


def test_law_firm_signature_required_in_production(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "webhook_secret", SECRET)
    body = b'{"lead_id": "x"}'
    assert verify_law_firm_signature(body, None) is False
    assert verify_law_firm_signature(body, "wrong") is False
    assert verify_law_firm_signature(body, _sign(body)) is True


async def test_flag_lead_rejects_private_webhook_url(client, auth_headers):
    await promote_admin("alice@example.com")
    for url in (
        "http://localhost:8080/hook",
        "http://127.0.0.1/hook",
        "http://10.0.0.5/hook",
        "ftp://example.com/hook",
    ):
        response = await client.post(
            "/api/v4/class-actions/leads",
            headers=auth_headers,
            json={
                "total_estimated_users": 10,
                "estimated_damages_cents": 1000,
                "law_firm_webhook_url": url,
            },
        )
        assert response.status_code == 422, (url, response.text)
