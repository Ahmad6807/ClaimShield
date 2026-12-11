"""OCR and text-extraction orchestration."""

from __future__ import annotations

import asyncio
import io

from app.config import settings
from app.integrations import textract_ocr
from app.utils.errors import DocumentProcessingError, ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class OCRResult:
    __slots__ = ("text", "confidence", "provider")

    def __init__(self, text: str, confidence: float, provider: str) -> None:
        self.text = text
        self.confidence = confidence
        self.provider = provider


def _extract_pdf(data: bytes) -> OCRResult:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as exc:  # pypdf raises many exception types
        raise DocumentProcessingError("The PDF could not be read") from exc

    text = "\n\n".join(page for page in pages if page).strip()
    if not text:
        raise DocumentProcessingError(
            "No selectable text was found in the PDF. Upload a text PDF or use the Textract provider for scans."
        )
    return OCRResult(text=text, confidence=0.98, provider="LOCAL_PDF")


def _extract_image(data: bytes) -> OCRResult:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise DocumentProcessingError(
            "Image OCR requires Tesseract support on the server. Configure OCR_PROVIDER=textract or upload a PDF."
        ) from exc

    try:
        image = Image.open(io.BytesIO(data))
        text = pytesseract.image_to_string(image)
        data_map = pytesseract.image_to_data(
            image, output_type=pytesseract.Output.DICT
        )
    except Exception as exc:  # pragma: no cover - depends on system binary
        raise DocumentProcessingError(
            "Tesseract could not process this image"
        ) from exc

    confidences = []
    for raw in data_map.get("conf", []):
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if value >= 0:
            confidences.append(value / 100.0)

    text = text.strip()
    if not text:
        raise DocumentProcessingError("No readable text was found in the image")
    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    return OCRResult(text=text, confidence=confidence, provider="TESSERACT")


def extract_text(
    data: bytes,
    mime_type: str,
    *,
    s3_bucket: str | None = None,
    s3_key: str | None = None,
) -> OCRResult:
    """Run the configured OCR provider. Intended to run in a worker thread."""

    if settings.ocr_provider == "textract":
        try:
            text, confidence = textract_ocr.extract_document_text(
                data, mime_type, s3_bucket=s3_bucket, s3_key=s3_key
            )
        except ServiceUnavailableError as exc:
            raise DocumentProcessingError(str(exc.message)) from exc
        if not text.strip():
            raise DocumentProcessingError("No readable text was found by Textract")
        return OCRResult(text=text.strip(), confidence=confidence, provider="AWS_TEXTRACT")

    if mime_type == "application/pdf":
        return _extract_pdf(data)
    if mime_type == "text/plain":
        try:
            return OCRResult(
                text=data.decode("utf-8").strip(),
                confidence=1.0,
                provider="PLAIN_TEXT",
            )
        except UnicodeDecodeError as exc:
            raise DocumentProcessingError("Text file is not valid UTF-8") from exc
    if mime_type in {"image/png", "image/jpeg", "image/jpg", "image/tiff", "image/webp"}:
        return _extract_image(data)
    raise DocumentProcessingError(f"Unsupported document type: {mime_type}")


async def extract_text_async(
    data: bytes,
    mime_type: str,
    *,
    s3_bucket: str | None = None,
    s3_key: str | None = None,
) -> OCRResult:
    return await asyncio.to_thread(
        extract_text,
        data,
        mime_type,
        s3_bucket=s3_bucket,
        s3_key=s3_key,
    )
