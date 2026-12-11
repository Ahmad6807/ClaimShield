"""AWS Textract OCR adapter."""

from __future__ import annotations

from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings
from app.utils.errors import ServiceUnavailableError

_IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg"}


def extract_document_text(
    data: bytes,
    mime_type: str,
    *,
    s3_bucket: str | None = None,
    s3_key: str | None = None,
) -> tuple[str, float]:
    """Return (text, confidence) from Textract.

    Synchronous Textract accepts raw bytes only for JPEG/PNG. PDF and TIFF
    documents must live in S3 and are passed via ``S3Object``.
    """

    client = boto3.client(
        "textract",
        region_name=settings.aws_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
    )

    kwargs: dict[str, Any]
    if mime_type in _IMAGE_TYPES:
        kwargs = {"Document": {"Bytes": data}}
    elif s3_bucket and s3_key:
        kwargs = {"Document": {"S3Object": {"Bucket": s3_bucket, "Name": s3_key}}}
    else:
        raise ServiceUnavailableError(
            "Textract requires S3 storage for PDF/TIFF documents"
        )

    try:
        response = client.detect_document_text(**kwargs)
    except (BotoCoreError, ClientError) as exc:
        raise ServiceUnavailableError("OCR provider is temporarily unavailable") from exc

    lines: list[str] = []
    confidences: list[float] = []
    for block in response.get("Blocks", []):
        if block.get("BlockType") == "LINE":
            text = block.get("Text")
            if text:
                lines.append(text)
            if block.get("Confidence") is not None:
                confidences.append(float(block["Confidence"]) / 100.0)

    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    return "\n".join(lines), confidence
