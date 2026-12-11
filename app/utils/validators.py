"""Validation helpers for uploads and common input."""

from __future__ import annotations

import re
from pathlib import Path

from app.utils.errors import UnprocessableError

_FILENAME_SAFE = re.compile(r"[^A-Za-z0-9._-]+")

_MIME_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/tiff": (b"II*\x00", b"MM\x00*"),
    "image/webp": (b"RIFF",),
}


def sanitize_filename(filename: str | None) -> str:
    name = Path(filename or "upload").name
    name = _FILENAME_SAFE.sub("_", name).strip("._")
    return name[:200] or "upload"


def validate_upload_signature(data: bytes, mime_type: str) -> None:
    """Reject files whose bytes do not match the declared MIME type.

    This is a defence-in-depth check, not antivirus scanning.
    """

    if mime_type == "text/plain":
        if b"\x00" in data:
            raise UnprocessableError("Text uploads must not contain binary data")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnprocessableError("Text uploads must be UTF-8 encoded") from exc
        return

    signatures = _MIME_SIGNATURES.get(mime_type)
    if not signatures:
        raise UnprocessableError(f"Unsupported file type: {mime_type}")
    if not data.startswith(signatures):
        raise UnprocessableError(
            "File contents do not match the declared content type"
        )
    if mime_type == "image/webp" and data[8:12] != b"WEBP":
        raise UnprocessableError("Invalid WebP file")


def ensure_within_dir(base: Path, candidate: Path) -> Path:
    """Resolve a path and ensure it stays under ``base``."""

    base_resolved = base.resolve()
    candidate_resolved = candidate.resolve()
    if base_resolved not in candidate_resolved.parents and candidate_resolved != base_resolved:
        raise UnprocessableError("Invalid storage path")
    return candidate_resolved
