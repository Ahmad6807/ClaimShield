from __future__ import annotations

import io
import uuid

import pytest
from reportlab.pdfgen import canvas

from app.services import ocr_service
from app.services.pii_redactor import redact_pii
from app.services.storage_service import LocalStorageBackend, get_storage
from app.tasks.session import _with_session
from app.utils.errors import DocumentProcessingError, NotFoundError, UnprocessableError


def _text_pdf(text: str) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, text)
    pdf.save()
    return buffer.getvalue()


async def test_local_pdf_and_text_ocr():
    result = ocr_service.extract_text(
        _text_pdf("Receipt total 1200 dollars"), "application/pdf"
    )
    assert "Receipt total 1200 dollars" in result.text
    assert result.provider == "LOCAL_PDF"
    assert result.confidence > 0.9

    plain = ocr_service.extract_text(b"plain receipt text", "text/plain")
    assert plain.text == "plain receipt text"
    assert plain.provider == "PLAIN_TEXT"

    with pytest.raises(DocumentProcessingError):
        ocr_service.extract_text(b"data", "application/zip")


async def test_storage_roundtrip_and_path_safety():
    storage = get_storage()
    key = f"tests/{uuid.uuid4()}.txt"
    await storage.save(key, b"stored", "text/plain")
    assert await storage.load(key) == b"stored"
    await storage.delete(key)
    with pytest.raises(NotFoundError):
        await storage.load(key)

    backend = LocalStorageBackend("tests/_tmp/storage")
    with pytest.raises(UnprocessableError):
        backend._path_for("../escape.txt")


async def test_pii_redaction_uses_luhn_and_ssn_patterns():
    text = "SSN 123-45-6789 card 4111 1111 1111 1111 bad 4111 1111 1111 1112"
    redacted = redact_pii(text)
    assert "123-45-6789" not in redacted
    assert "4111 1111 1111 1111" not in redacted
    assert "4111 1111 1111 1112" in redacted
    assert redacted.count("[REDACTED_CARD]") == 1


async def test_task_session_helper_uses_fresh_engine():
    from sqlalchemy import text

    async def work(session):
        return (await session.execute(text("SELECT 1"))).scalar_one()

    assert await _with_session(work) == 1
