from __future__ import annotations

import io

from pypdf import PdfReader
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import CourtFormVersion
from tests.utils import promote_admin


def make_form_pdf(fields: tuple[str, ...] = ("plaintiff_name", "claim_amount")) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(100, 750, "Official Sample Court Form")
    y = 700
    for field in fields:
        pdf.drawString(80, y + 4, field.replace("_", " ").title())
        pdf.acroForm.textfield(
            name=field, x=260, y=y, width=250, height=20, borderStyle="inset"
        )
        y -= 40
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


UPLOAD_DATA = {
    "state": "CA",
    "county": "Los Angeles",
    "court_name": "Los Angeles Small Claims Court",
    "form_type": "plaintiff_claim",
    "title": "Plaintiff's Claim and Order",
    "source_url": "https://courts.ca.gov/sample-form.pdf",
}


async def _upload(client, headers) -> dict:
    response = await client.post(
        "/api/v3/admin/court-forms/upload",
        headers=headers,
        data=UPLOAD_DATA,
        files={"file": ("form.pdf", make_form_pdf(), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_upload_extracts_acrofields(client, auth_headers):
    await promote_admin("alice@example.com")
    body = await _upload(client, auth_headers)
    assert body["review_status"] == "DRAFT"
    assert body["field_count"] == 2
    assert set(body["fields"]) == {"plaintiff_name", "claim_amount"}

    fields = await client.get(
        f"/api/v3/admin/court-forms/{body['court_form_id']}/fields",
        headers=auth_headers,
    )
    assert fields.status_code == 200, fields.text
    assert set(fields.json()["fields"]) == {"plaintiff_name", "claim_amount"}
    assert fields.json()["mapping"] == {}


async def test_mapping_preview_and_verify(client, auth_headers):
    await promote_admin("alice@example.com")
    body = await _upload(client, auth_headers)
    form_id = body["court_form_id"]

    bad = await client.put(
        f"/api/v3/admin/court-forms/{form_id}/mapping",
        headers=auth_headers,
        json={"mapping": {"not_a_field": {"source": "user.full_name"}}},
    )
    assert bad.status_code == 422, bad.text

    saved = await client.put(
        f"/api/v3/admin/court-forms/{form_id}/mapping",
        headers=auth_headers,
        json={
            "mapping": {
                "plaintiff_name": {"source": "user.full_name", "required": True},
                "claim_amount": {"source": "case.claim_amount", "format": "money"},
            }
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["mapped_fields"] == 2
    assert saved.json()["review_status"] == "DRAFT"

    preview = await client.get(
        f"/api/v3/admin/court-forms/{form_id}/preview", headers=auth_headers
    )
    assert preview.status_code == 200, preview.text
    assert preview.headers["content-type"] == "application/pdf"
    assert preview.content.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(preview.content))
    assert len(reader.pages) == 2
    filled = reader.get_fields() or {}
    assert filled["plaintiff_name"]["/V"] == "Sample Consumer"

    verified = await client.post(
        f"/api/v3/admin/court-forms/{form_id}/verify", headers=auth_headers
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["review_status"] == "VERIFIED"

    async with AsyncSessionLocal() as session:
        version = (await session.execute(select(CourtFormVersion))).scalars().one()
    assert version.review_status == "VERIFIED"
    assert version.approved_by is not None


async def test_verify_requires_mapping(client, auth_headers):
    await promote_admin("alice@example.com")
    body = await _upload(client, auth_headers)
    response = await client.post(
        f"/api/v3/admin/court-forms/{body['court_form_id']}/verify",
        headers=auth_headers,
    )
    assert response.status_code == 409, response.text


async def test_non_admin_cannot_use_ops_pipeline(client, auth_headers):
    response = await client.post(
        "/api/v3/admin/court-forms/upload",
        headers=auth_headers,
        data=UPLOAD_DATA,
        files={"file": ("form.pdf", make_form_pdf(), "application/pdf")},
    )
    assert response.status_code == 403


async def test_presigned_url_requires_s3(client, auth_headers):
    from tests.utils import setup_ready_case

    case_id = await setup_ready_case(client, auth_headers)
    documents = await client.get(
        f"/api/v1/cases/{case_id}/documents", headers=auth_headers
    )
    assert documents.status_code == 200, documents.text
    document_id = documents.json()["items"][0]["id"]

    response = await client.get(
        f"/api/v3/storage/presigned-url/{document_id}", headers=auth_headers
    )
    assert response.status_code == 409, response.text
