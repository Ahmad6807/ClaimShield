"""Celery tasks for document processing."""

from __future__ import annotations

import uuid

from app.services.document_service import process_document_pipeline
from app.tasks.celery_app import celery_app
from app.tasks.session import run_task
from app.utils.logger import get_logger

logger = get_logger(__name__)


@celery_app.task(
    bind=True,
    name="documents.process",
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
)
def process_document_task(self, document_id: str) -> str:
    parsed = uuid.UUID(document_id)

    async def work(session):
        await process_document_pipeline(session, parsed)
        return document_id

    try:
        return run_task(work)
    except Exception as exc:
        logger.warning(
            "document_task_retry",
            document_id=document_id,
            attempt=self.request.retries + 1,
            error=str(exc),
        )
        raise self.retry(exc=exc)
