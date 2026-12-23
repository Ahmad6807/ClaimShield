from __future__ import annotations

from app.database import AsyncSessionLocal
from app.models import EmailThread
from sqlalchemy import select
from tests.utils import create_case


async def test_start_negotiation_provisions_email(client, auth_headers):
    case = await create_case(client, auth_headers)
    response = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/start",
        headers=auth_headers,
        json={"guardrails": {"min_accept_pct": 0.8}},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["claimshield_email"].startswith("case-")
    assert body["current_state"] == "AWAITING_REPLY"

    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(EmailThread))).scalars().all()
    assert len(rows) == 1


async def test_ses_inbound_classifies_and_pauses_for_approval(client, auth_headers):
    case = await create_case(client, auth_headers)
    started = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/start", headers=auth_headers
    )
    thread_id = started.json()["id"]

    inbound = {
        "thread_id": thread_id,
        "email": {
            "from": "support@acme.example",
            "subject": "Re: your claim",
            "text": "We can offer a partial refund of $500.",
        },
    }
    response = await client.post("/api/v4/webhooks/ses-inbound", json=inbound)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "processed"
    assert body["requires_user_approval"] is True

    messages = await client.get(
        f"/api/v4/cases/{case['id']}/negotiation/messages", headers=auth_headers
    )
    assert messages.status_code == 200
    assert len(messages.json()) == 2  # inbound + outbound


async def test_approve_reply_clears_approval(client, auth_headers):
    case = await create_case(client, auth_headers)
    started = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/start", headers=auth_headers
    )
    thread_id = started.json()["id"]
    inbound = {
        "thread_id": thread_id,
        "email": {"from": "x@y.com", "subject": "offer", "text": "We offer $500."},
    }
    processed = await client.post("/api/v4/webhooks/ses-inbound", json=inbound)
    assert processed.status_code == 200

    # find the outbound message requiring approval
    messages = await client.get(
        f"/api/v4/cases/{case['id']}/negotiation/messages", headers=auth_headers
    )
    outbound = [m for m in messages.json() if m["requires_user_approval"]][0]

    response = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/approve",
        headers=auth_headers,
        json={"message_id": outbound["id"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["requires_user_approval"] is False


async def test_approve_rejects_inbound_message(client, auth_headers):
    case = await create_case(client, auth_headers)
    started = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/start", headers=auth_headers
    )
    thread_id = started.json()["id"]
    processed = await client.post(
        "/api/v4/webhooks/ses-inbound",
        json={
            "thread_id": thread_id,
            "email": {"from": "x@y.com", "subject": "offer", "text": "We offer $500."},
        },
    )
    assert processed.status_code == 200, processed.text

    messages = await client.get(
        f"/api/v4/cases/{case['id']}/negotiation/messages", headers=auth_headers
    )
    inbound = [m for m in messages.json() if m["direction"] == "INBOUND"][0]
    response = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/approve",
        headers=auth_headers,
        json={"message_id": inbound["id"]},
    )
    assert response.status_code == 422, response.text


async def test_approve_rejects_other_users_case(
    client, auth_headers, second_auth_headers
):
    case = await create_case(client, auth_headers)
    started = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/start", headers=auth_headers
    )
    thread_id = started.json()["id"]
    processed = await client.post(
        "/api/v4/webhooks/ses-inbound",
        json={
            "thread_id": thread_id,
            "email": {"from": "x@y.com", "subject": "offer", "text": "We offer $500."},
        },
    )
    assert processed.status_code == 200

    messages = await client.get(
        f"/api/v4/cases/{case['id']}/negotiation/messages", headers=auth_headers
    )
    outbound = [m for m in messages.json() if m["direction"] == "OUTBOUND"][0]
    response = await client.post(
        f"/api/v4/cases/{case['id']}/negotiation/approve",
        headers=second_auth_headers,
        json={"message_id": outbound["id"]},
    )
    assert response.status_code == 403, response.text
