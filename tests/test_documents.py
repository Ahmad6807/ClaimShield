from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import AuditLog, Document
from tests.utils import create_case, setup_ready_case, upload_text


async def test_upload_ocr_pii_redaction_and_case_advancement(client, auth_headers):
    case = await create_case(client, auth_headers)
    case_id = case["id"]

    receipt = await upload_text(
        client,
        auth_headers,
        case_id,
        "RECEIPT",
        "ACME RECEIPT\nLaptop model X1\nPaid $1,200.00\n"
        "SSN 123-45-6789\nVisa 4111 1111 1111 1111\n",
        filename="receipt.txt",
    )
    assert receipt.status_code == 202, receipt.text
    receipt_body = receipt.json()
    assert receipt_body["status"] == "PENDING"
    assert receipt_body["task_id"] == f"doc-{receipt_body['id']}"

    document = await client.get(
        f"/api/v1/cases/{case_id}/documents/{receipt_body['id']}",
        headers=auth_headers,
    )
    assert document.status_code == 200, document.text
    body = document.json()
    assert body["is_processed"] is True
    assert body["ocr_provider"] == "PLAIN_TEXT"
    assert body["ocr_confidence"] == 1.0
    assert "[REDACTED_SSN]" in body["extracted_text"]
    assert "[REDACTED_CARD]" in body["extracted_text"]
    assert "123-45-6789" not in body["extracted_text"]
    assert "4111 1111 1111 1111" not in body["extracted_text"]

    task = await client.get(
        f"/api/v1/tasks/{receipt_body['task_id']}", headers=auth_headers
    )
    assert task.status_code == 200
    assert task.json()["status"] == "COMPLETED"

    # READY_FOR_REVIEW means every uploaded document finished processing.
    # Letter generation separately enforces that a receipt and denial exist.
    after_first = await client.get(
        f"/api/v1/cases/{case_id}", headers=auth_headers
    )
    assert after_first.json()["status"] == "READY_FOR_REVIEW"

    denial = await upload_text(
        client,
        auth_headers,
        case_id,
        "DENIAL_LETTER",
        "ACME\nClaim denied: warranty expired.\n",
        filename="denial.txt",
    )
    assert denial.status_code == 202, denial.text

    ready = await client.get(f"/api/v1/cases/{case_id}", headers=auth_headers)
    assert ready.status_code == 200
    assert ready.json()["status"] == "READY_FOR_REVIEW"
    assert len(ready.json()["documents"]) == 2

    async with AsyncSessionLocal() as session:
        processed_logs = list(
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.case_id == uuid.UUID(case_id),
                        AuditLog.action == "DOCUMENT_PROCESSED",
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(processed_logs) == 2

    download = await client.get(
        f"/api/v1/cases/{case_id}/documents/{receipt_body['id']}/download",
        headers=auth_headers,
    )
    assert download.status_code == 200
    assert download.content.startswith(b"ACME RECEIPT")
    assert download.headers["content-type"].startswith("text/plain")


async def test_upload_validation(client, auth_headers):
    case = await create_case(client, auth_headers)
    case_id = case["id"]

    bad_type = await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=auth_headers,
        data={"document_type": "GENERATED_DEMAND"},
        files={"file": ("x.txt", b"hello", "text/plain")},
    )
    assert bad_type.status_code == 422
    assert bad_type.json()["error"]["code"] in {"unprocessable", "validation_error"}

    fake_pdf = await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=auth_headers,
        data={"document_type": "RECEIPT"},
        files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")},
    )
    assert fake_pdf.status_code == 422
    assert "contents" in fake_pdf.json()["error"]["message"].lower()

    unsupported = await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=auth_headers,
        data={"document_type": "RECEIPT"},
        files={"file": ("x.exe", b"\x00\x01", "application/octet-stream")},
    )
    assert unsupported.status_code == 422

    oversized = await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=auth_headers,
        data={"document_type": "RECEIPT"},
        files={"file": ("big.txt", b"a" * (2 * 1024 * 1024 + 1), "text/plain")},
    )
    assert oversized.status_code == 413


async def test_processing_failure_is_recorded(client, auth_headers):
    case = await create_case(client, auth_headers)
    case_id = case["id"]

    broken = await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=auth_headers,
        data={"document_type": "DENIAL_LETTER"},
        files={
            "file": ("broken.pdf", b"%PDF-1.4\nnot a real pdf", "application/pdf")
        },
    )
    assert broken.status_code == 202, broken.text
    document_id = broken.json()["id"]

    document = await client.get(
        f"/api/v1/cases/{case_id}/documents/{document_id}", headers=auth_headers
    )
    assert document.status_code == 200
    assert document.json()["is_processed"] is False
    assert document.json()["processing_error"]

    task = await client.get(
        f"/api/v1/tasks/{broken.json()['task_id']}", headers=auth_headers
    )
    assert task.status_code == 200
    assert task.json()["status"] == "FAILED"

    # A failed document keeps the case in processing rather than advancing it.
    case_detail = await client.get(f"/api/v1/cases/{case_id}", headers=auth_headers)
    assert case_detail.json()["status"] == "PROCESSING_DOCS"


async def test_failed_extra_document_does_not_block_ready_case(client, auth_headers):
    case_id = await setup_ready_case(client, auth_headers)

    broken = await client.post(
        f"/api/v1/cases/{case_id}/documents",
        headers=auth_headers,
        data={"document_type": "RECEIPT"},
        files={
            "file": ("broken.pdf", b"%PDF-1.4\nnot a real pdf", "application/pdf")
        },
    )
    assert broken.status_code == 202, broken.text

    document = await client.get(
        f"/api/v1/cases/{case_id}/documents/{broken.json()['id']}",
        headers=auth_headers,
    )
    assert document.json()["processing_error"]

    case = await client.get(f"/api/v1/cases/{case_id}", headers=auth_headers)
    assert case.json()["status"] == "READY_FOR_REVIEW"


async def test_documents_are_isolated_between_users(
    client, auth_headers, second_auth_headers
):
    case = await create_case(client, auth_headers)
    upload = await upload_text(
        client, auth_headers, case["id"], "RECEIPT", "receipt text\n"
    )
    assert upload.status_code == 202
    document_id = upload.json()["id"]

    other_get = await client.get(
        f"/api/v1/cases/{case['id']}/documents/{document_id}",
        headers=second_auth_headers,
    )
    assert other_get.status_code == 404

    other_upload = await upload_text(
        client, second_auth_headers, case["id"], "RECEIPT", "intrusion\n"
    )
    assert other_upload.status_code == 404


async def test_document_sha256_is_recorded(client, auth_headers):
    case = await create_case(client, auth_headers)
    upload = await upload_text(
        client, auth_headers, case["id"], "RECEIPT", "hash me\n"
    )
    assert upload.status_code == 202

    async with AsyncSessionLocal() as session:
        document = await session.get(Document, uuid.UUID(upload.json()["id"]))
    assert document is not None
    assert document.sha256 is not None
    assert len(document.sha256) == 64
