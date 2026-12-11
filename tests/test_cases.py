from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import AuditLog
from tests.utils import create_case


async def test_case_crud_and_audit(client, auth_headers):
    case = await create_case(client, auth_headers)
    assert case["status"] == "DRAFT"
    assert case["company_name"] == "Acme Appliances"

    listing = await client.get("/api/v1/cases", headers=auth_headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == case["id"]

    detail = await client.get(f"/api/v1/cases/{case['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["documents"] == []

    update = await client.patch(
        f"/api/v1/cases/{case['id']}",
        headers=auth_headers,
        json={"item_model": "Cool-6000", "claim_amount": "1750.00"},
    )
    assert update.status_code == 200, update.text
    assert update.json()["item_model"] == "Cool-6000"
    assert update.json()["claim_amount"] == "1750.00"

    async with AsyncSessionLocal() as session:
        logs = list(
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.case_id == uuid.UUID(case["id"]))
                )
            )
            .scalars()
            .all()
        )
    actions = {log.action for log in logs}
    assert {"CASE_CREATED", "CASE_UPDATED"}.issubset(actions)

    delete = await client.delete(f"/api/v1/cases/{case['id']}", headers=auth_headers)
    assert delete.status_code == 200
    assert delete.json()["message"] == "Case deleted"

    gone = await client.get(f"/api/v1/cases/{case['id']}", headers=auth_headers)
    assert gone.status_code == 404


async def test_cases_are_isolated_between_users(
    client, auth_headers, second_auth_headers
):
    case = await create_case(client, auth_headers)

    other_get = await client.get(
        f"/api/v1/cases/{case['id']}", headers=second_auth_headers
    )
    assert other_get.status_code == 404

    other_update = await client.patch(
        f"/api/v1/cases/{case['id']}",
        headers=second_auth_headers,
        json={"item_model": "Hijacked"},
    )
    assert other_update.status_code == 404

    other_list = await client.get("/api/v1/cases", headers=second_auth_headers)
    assert other_list.status_code == 200
    assert other_list.json()["total"] == 0


async def test_invalid_state_transition(client, auth_headers):
    case = await create_case(client, auth_headers)
    response = await client.post(
        f"/api/v1/cases/{case['id']}/transition",
        headers=auth_headers,
        json={"status": "SENT"},
    )
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "conflict"
    assert "DRAFT" in error["message"]

    system_transition = await client.post(
        f"/api/v1/cases/{case['id']}/transition",
        headers=auth_headers,
        json={"status": "PROCESSING_DOCS"},
    )
    assert system_transition.status_code == 409


async def test_pagination_and_status_filter(client, auth_headers):
    for index in range(3):
        await create_case(
            client, auth_headers, item_description=f"Device {index}"
        )

    page = await client.get(
        "/api/v1/cases?page=1&per_page=2", headers=auth_headers
    )
    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 2

    draft = await client.get("/api/v1/cases?status=DRAFT", headers=auth_headers)
    assert draft.status_code == 200
    assert draft.json()["total"] == 3

    signed = await client.get("/api/v1/cases?status=SIGNED", headers=auth_headers)
    assert signed.status_code == 200
    assert signed.json()["total"] == 0
