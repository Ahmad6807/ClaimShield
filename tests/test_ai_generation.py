from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import AuditLog, LegalKnowledge
from tests.utils import create_case, setup_ready_case, upload_text


async def test_generate_letter_and_download_pdf(client, auth_headers):
    case_id = await setup_ready_case(client, auth_headers)

    generated = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=auth_headers,
        json={"tone": "firm"},
    )
    assert generated.status_code == 202, generated.text
    task_id = generated.json()["task_id"]
    assert task_id.startswith(f"letter-{case_id}-")

    status = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert status.status_code == 200
    assert status.json()["status"] == "COMPLETED"

    letter = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
    )
    assert letter.status_code == 200, letter.text
    body = letter.json()
    assert body["version"] == 1
    assert body["tone"] == "firm"
    assert "Acme Appliances" in body["letter_text"]
    assert "not legal advice" in body["letter_text"].lower()
    assert body["has_disclaimer"] is True
    assert body["citation_verified"] is True
    assert body["pdf_download_url"].endswith("/generated-letter/pdf")

    pdf = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter/pdf", headers=auth_headers
    )
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")

    async with AsyncSessionLocal() as session:
        logs = list(
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.case_id == uuid.UUID(case_id),
                        AuditLog.action.in_(
                            ["LETTER_GENERATION_STARTED", "LETTER_GENERATED"]
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(logs) == 2


async def test_regeneration_creates_new_version(client, auth_headers):
    case_id = await setup_ready_case(client, auth_headers)

    first = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=auth_headers,
        json={"tone": "professional"},
    )
    assert first.status_code == 202
    second = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=auth_headers,
        json={"tone": "firm"},
    )
    assert second.status_code == 202
    assert second.json()["task_id"].endswith("-2")

    letter = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
    )
    assert letter.status_code == 200
    assert letter.json()["version"] == 2
    assert letter.json()["tone"] == "firm"


async def test_generation_requires_both_document_types(client, auth_headers):
    case = await create_case(client, auth_headers)
    only_receipt = await upload_text(
        client, auth_headers, case["id"], "RECEIPT", "receipt only\n"
    )
    assert only_receipt.status_code == 202

    status = await client.get(f"/api/v1/cases/{case['id']}", headers=auth_headers)
    assert status.json()["status"] == "READY_FOR_REVIEW"

    response = await client.post(
        f"/api/v1/cases/{case['id']}/generate-letter",
        headers=auth_headers,
        json={"tone": "professional"},
    )
    assert response.status_code == 409
    assert "DENIAL_LETTER" in response.json()["error"]["details"]["missing_document_types"]


async def test_failed_generation_is_reported_by_task_status(
    client, auth_headers, monkeypatch
):
    case_id = await setup_ready_case(client, auth_headers)

    async def provider_failure(*_args, **_kwargs):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr("app.tasks.local.generate_demand_letter", provider_failure)

    generated = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=auth_headers,
        json={"tone": "professional"},
    )
    assert generated.status_code == 202

    status = await client.get(
        f"/api/v1/tasks/{generated.json()['task_id']}", headers=auth_headers
    )
    assert status.status_code == 200
    assert status.json()["status"] == "FAILED"

    letter = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
    )
    assert letter.status_code == 404


async def test_generation_blocked_before_review(client, auth_headers):
    case = await create_case(client, auth_headers)
    response = await client.post(
        f"/api/v1/cases/{case['id']}/generate-letter",
        headers=auth_headers,
        json={"tone": "professional"},
    )
    assert response.status_code == 409
    assert "READY_FOR_REVIEW" in response.json()["error"]["message"]


async def test_rag_citations_and_signing_lock(client, auth_headers):
    async with AsyncSessionLocal() as session:
        session.add(
            LegalKnowledge(
                chunk_text=(
                    "The Magnuson-Moss Warranty Act, 15 U.S.C. § 2304, requires "
                    "a warrantor offering a full warranty to remedy a consumer "
                    "product that fails to conform within a reasonable time."
                ),
                statute_name="Magnuson-Moss Warranty Act, 15 U.S.C. § 2304",
                jurisdiction="US",
                category="WARRANTY",
                source_document="test-source.pdf",
            )
        )
        await session.commit()

    case_id = await setup_ready_case(client, auth_headers)
    generated = await client.post(
        f"/api/v1/cases/{case_id}/generate-letter",
        headers=auth_headers,
        json={"tone": "firm"},
    )
    assert generated.status_code == 202

    letter = await client.get(
        f"/api/v1/cases/{case_id}/generated-letter", headers=auth_headers
    )
    body = letter.json()
    assert "Magnuson-Moss" in body["letter_text"]
    assert "15 U.S.C. § 2304" in body["letter_text"]
    assert body["citation_verified"] is True

    signed = await client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=auth_headers,
        json={"status": "SIGNED", "note": "Signed by consumer"},
    )
    assert signed.status_code == 200, signed.text
    assert signed.json()["status"] == "SIGNED"

    locked_edit = await client.patch(
        f"/api/v1/cases/{case_id}",
        headers=auth_headers,
        json={"item_model": "Changed after signing"},
    )
    assert locked_edit.status_code == 409

    sent = await client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=auth_headers,
        json={"status": "SENT"},
    )
    assert sent.status_code == 200
    assert sent.json()["status"] == "SENT"


async def test_signing_requires_generated_letter(client, auth_headers):
    case_id = await setup_ready_case(client, auth_headers)
    transition = await client.post(
        f"/api/v1/cases/{case_id}/transition",
        headers=auth_headers,
        json={"status": "SIGNED"},
    )
    assert transition.status_code == 409
    assert "demand letter" in transition.json()["error"]["message"].lower()
