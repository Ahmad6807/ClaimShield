from __future__ import annotations

from httpx import AsyncClient, Response
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import User

PASSWORD = "password123"


async def login_user(
    client: AsyncClient,
    email: str,
    *,
    full_name: str = "Test User",
    state: str = "CA",
) -> dict[str, str]:
    register = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "full_name": full_name,
            "state_jurisdiction": state,
        },
    )
    assert register.status_code == 201, register.text
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def create_case(
    client: AsyncClient, headers: dict[str, str], **overrides
) -> dict:
    payload = {
        "item_description": "Smart refrigerator",
        "company_name": "Acme Appliances",
        "item_category": "Appliances",
        "item_model": "Cool-5000",
        "company_contact_email": "warranty@acme.example",
        "purchase_price": "1899.00",
        "claim_amount": "1899.00",
        "warranty_period_days": 365,
        "denial_reason": "The claim was denied because the warranty had expired.",
        **overrides,
    }
    response = await client.post("/api/v1/cases", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def upload_text(
    client: AsyncClient,
    headers: dict[str, str],
    case_id: str,
    document_type: str,
    text: str,
    *,
    filename: str = "document.txt",
) -> Response:
    return await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=headers,
        data={"document_type": document_type},
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
    )


async def promote_admin(email: str) -> None:
    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one()
        user.role = "ADMIN"
        await session.commit()


async def setup_sent_case(
    client: AsyncClient, headers: dict[str, str], **case_overrides
) -> str:
    overrides = {"zip_code": "90001", **case_overrides}
    case_id = await setup_ready_case(client, headers, **overrides)
    generated = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=headers,
        json={"tone": "firm"},
    )
    assert generated.status_code == 202, generated.text
    letter = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter", headers=headers
    )
    assert letter.status_code == 200, letter.text
    signed = await client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=headers,
        json={"status": "SIGNED"},
    )
    assert signed.status_code == 200, signed.text
    sent = await client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=headers,
        json={"status": "SENT"},
    )
    assert sent.status_code == 200, sent.text
    return case_id


async def setup_ready_case(
    client: AsyncClient, headers: dict[str, str], **case_overrides
) -> str:
    case = await create_case(client, headers, **case_overrides)
    receipt = await upload_text(
        client,
        headers,
        case["id"],
        "RECEIPT",
        "ACME APPLIANCES\nReceipt\nSmart refrigerator Cool-5000\nTotal paid: $1,899.00\n"
        "Customer SSN 123-45-6789\nCard 4111 1111 1111 1111\n",
        filename="receipt.txt",
    )
    assert receipt.status_code == 202, receipt.text
    denial = await upload_text(
        client,
        headers,
        case["id"],
        "DENIAL_LETTER",
        "ACME APPLIANCES\nWarranty claim denial\nReason: the warranty expired.\n",
        filename="denial.txt",
    )
    assert denial.status_code == 202, denial.text

    detail = await client.get(f"/api/v1/cases/{case['id']}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == "READY_FOR_REVIEW", detail.text
    return case["id"]
