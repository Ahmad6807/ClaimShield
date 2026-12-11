"""AcroForm-preserving PDF utilities for court forms.

The engine keeps form fields intact. A flattened copy can be produced for
physical mail, but the stored artifact remains fillable and reproducible.
"""

from __future__ import annotations

import io
from collections.abc import Iterable
from typing import Any

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, IndirectObject
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from app.utils.errors import UnprocessableError

_MAX_PAGES = 200

# Active-content keys that must never survive template ingestion.
_DANGEROUS_KEYS = {
    "/JavaScript",
    "/JS",
    "/OpenAction",
    "/AA",
    "/Launch",
    "/EmbeddedFiles",
    "/RichMedia",
    "/Movie",
    "/Sound",
}


class PDFFormError(UnprocessableError):
    code = "invalid_court_form"


def _reader(data: bytes) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise PDFFormError("Encrypted court-form PDFs are not supported")
    except PDFFormError:
        raise
    except Exception as exc:
        raise PDFFormError("The court-form file is not a readable PDF") from exc
    if not reader.pages:
        raise PDFFormError("The court-form PDF has no pages")
    if len(reader.pages) > _MAX_PAGES:
        raise PDFFormError("The court-form PDF exceeds the page limit")
    return reader


def _strip_dangerous_keys(value: Any, depth: int = 0) -> None:
    if depth > 20:
        return
    if isinstance(value, IndirectObject):
        value = value.get_object()
    if isinstance(value, DictionaryObject):
        for key in list(value.keys()):
            if key in _DANGEROUS_KEYS:
                del value[key]
            else:
                _strip_dangerous_keys(value[key], depth + 1)
    elif isinstance(value, list):
        for item in value:
            _strip_dangerous_keys(item, depth + 1)


def sanitize_pdf(data: bytes) -> tuple[bytes, int]:
    """Return a rewritten PDF without active content and its page count."""

    reader = _reader(data)
    page_count = len(reader.pages)
    _strip_dangerous_keys(reader.trailer.get("/Root"))

    for page in reader.pages:
        _strip_dangerous_keys(page)
        annotations = page.get("/Annots")
        if annotations:
            try:
                for annotation in annotations:
                    obj = annotation.get_object()
                    # Preserve AcroForm widgets; strip action attachments.
                    if obj.get("/Subtype") != "/Widget":
                        obj.pop("/A", None)
            except Exception:
                # Annotation cleanup is best-effort; the PDF was still parsed.
                continue

    writer = PdfWriter()
    writer.append(reader)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue(), page_count


def list_fields(data: bytes) -> dict[str, dict[str, Any]]:
    reader = _reader(data)
    try:
        fields = reader.get_fields() or {}
    except Exception as exc:
        raise PDFFormError("The PDF's AcroForm fields could not be read") from exc
    result: dict[str, dict[str, Any]] = {}
    for name, field in fields.items():
        result[str(name)] = {
            "field_type": str(field.get("/FT", "")),
            "alternate_name": str(field.get("/TU", "") or ""),
            "value": str(field.get("/V", "") or ""),
        }
    return result


def count_pages(data: bytes) -> int:
    return len(_reader(data).pages)


def fill_form(data: bytes, values: dict[str, str]) -> bytes:
    """Fill AcroFields while preserving the form dictionary."""

    reader = _reader(data)
    writer = PdfWriter()
    writer.append(reader)
    if not values:
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()

    try:
        for page in writer.pages:
            writer.update_page_form_field_values(page, values, auto_regenerate=True)
        # Some generate appearances lazily; regenerate once if supported.
        try:
            writer.set_need_appearances_writer(True)
        except Exception:
            pass
    except Exception as exc:
        raise PDFFormError("Court form fields could not be filled") from exc

    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def add_disclaimer_page(
    data: bytes,
    *,
    title: str,
    disclaimer: str,
    source_note: str | None = None,
) -> bytes:
    """Prepend a separate cover page; never modify the court's own pages."""

    reader = _reader(data)
    cover_buffer = io.BytesIO()
    pdf = canvas.Canvas(cover_buffer, pagesize=LETTER)
    width, height = LETTER
    pdf.setTitle(title)
    pdf.setAuthor("ClaimShield AI")
    pdf.setSubject("Automated court-form preparation")
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(0.9 * inch, height - 1.0 * inch, "ClaimShield AI")
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(0.9 * inch, height - 1.3 * inch, title[:90])
    pdf.setFont("Helvetica", 10)
    y = height - 1.8 * inch
    for line in disclaimer.splitlines():
        pdf.drawString(0.9 * inch, y, line[:95])
        y -= 16
    y -= 14
    if source_note:
        pdf.setFont("Helvetica-Oblique", 8.5)
        for line in source_note.splitlines():
            pdf.drawString(0.9 * inch, y, line[:110])
            y -= 13
    pdf.setFont("Helvetica", 8)
    pdf.drawString(
        0.9 * inch,
        0.75 * inch,
        "Cover page generated by ClaimShield AI. The attached form was not altered.",
    )
    pdf.showPage()
    pdf.save()

    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(cover_buffer.getvalue())))
    writer.append(reader)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def field_names(data: bytes) -> Iterable[str]:
    return list_fields(data).keys()
