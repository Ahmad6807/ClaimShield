"""Data retention helpers.

Raw uploaded files (receipts, bank statements) are deleted after a retention
window while the extracted text and generated documents are kept.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.document import Document
from app.services.storage_service import StorageService, get_storage
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def purge_raw_uploads(
    db: AsyncSession,
    storage: StorageService | None = None,
    retention_days: int | None = None,
) -> int:
    storage = storage or get_storage()
    days = retention_days if retention_days is not None else settings.raw_upload_retention_days
    cutoff = datetime.now(UTC) - timedelta(days=days)
    stmt = select(Document).where(
        Document.created_at < cutoff,
        Document.raw_purged_at.is_(None),
        Document.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    docs = list(result.scalars().all())
    purged = 0
    for doc in docs:
        try:
            await storage.delete(doc.s3_key)
        except Exception as exc:  # pragma: no cover - best effort
            logger.warning("raw_purge_delete_failed", document_id=str(doc.id), error=str(exc))
        doc.raw_purged_at = datetime.now(UTC)
        purged += 1
    await db.commit()
    logger.info("raw_uploads_purged", count=purged, cutoff=cutoff.isoformat())
    return purged
