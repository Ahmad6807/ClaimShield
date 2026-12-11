from __future__ import annotations

from tests.utils import setup_ready_case

SECRET = "test-webhook-secret-that-is-long-enough"


async def test_webhooks_require_secret(client):
    response = await client.post("/api/v1/webhooks/sendgrid", json=[])
    assert response.status_code == 401

    bad = await client.post(
        "/api/v1/webhooks/sendgrid",
        json=[],
        headers={"X-Webhook-Secret": "wrong"},
    )
    assert bad.status_code == 401


async def test_docusign_completion_marks_case_signed(client, auth_headers):
    case_id = await setup_ready_case(client, auth_headers)
    generated = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=auth_headers,
        json={"tone": "professional"},
    )
    assert generated.status_code == 202

    response = await client.post(
        "/api/v1/webhooks/docusign",
        headers={"X-Webhook-Secret": SECRET},
        json={
            "event": "envelope-completed",
            "data": {
                "envelopeId": "envelope-123",
                "status": "completed",
                "textCustomFields": [{"name": "caseId", "value": case_id}],
            },
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["transitioned"] is True

    detail = await client.get(f"/api/v1/cases/{case_id}", headers=auth_headers)
    assert detail.json()["status"] == "SIGNED"


async def test_sendgrid_events_are_audited(client):
    response = await client.post(
        "/api/v1/webhooks/sendgrid",
        headers={"X-Webhook-Secret": SECRET},
        json=[
            {"event": "delivered", "email": "consumer@example.com"},
            {"event": "open", "email": "consumer@example.com"},
        ],
    )
    assert response.status_code == 200
    assert response.json() == {"received": True, "events": 2}
