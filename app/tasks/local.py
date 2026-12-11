"""In-process background execution for local development and tests.

Starlette BackgroundTasks run after the response is sent. Each task opens its
own session so it does not depend on a request-scoped session lifecycle.
"""

from __future__ import annotations

import uuid

from app.database import AsyncSessionLocal
from app.models.enums import LetterTone
from app.services.ai_service import generate_letter_failure_audit, generate_demand_letter
from app.services.analytics_service import (
    refresh_materialized_views,
    refresh_patterns,
)
from app.services.court_form_service import generate_court_form
from app.services.document_service import process_document_pipeline
from app.services.mail_service import submit_batch
from app.services.response_service import analyze_response
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def process_document_locally(document_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        try:
            await process_document_pipeline(session, document_id)
        except Exception:
            # The pipeline already persisted the failure and audit entry.
            logger.exception("local_document_task_failed", document_id=str(document_id))


async def generate_letter_locally(
    case_id: uuid.UUID, tone: LetterTone, version: int
) -> None:
    async with AsyncSessionLocal() as session:
        try:
            await generate_demand_letter(session, case_id, tone=tone, version=version)
        except Exception as exc:
            logger.exception("local_letter_task_failed", case_id=str(case_id))
            try:
                await session.rollback()
                await generate_letter_failure_audit(
                    session, case_id, str(exc), version=version
                )
            except Exception:  # pragma: no cover - defensive
                logger.exception("letter_failure_audit_failed", case_id=str(case_id))


async def generate_court_form_locally(generated_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        try:
            await generate_court_form(session, generated_id)
        except Exception:
            logger.exception("local_court_form_task_failed", generated_id=str(generated_id))


async def submit_mail_locally(batch_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        try:
            await submit_batch(session, batch_id)
        except Exception:
            logger.exception("local_mail_task_failed", batch_id=str(batch_id))


async def analyze_response_locally(response_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as session:
        try:
            await analyze_response(session, response_id)
        except Exception:
            logger.exception("local_response_task_failed", response_id=str(response_id))


async def refresh_analytics_locally() -> None:
    async with AsyncSessionLocal() as session:
        try:
            await refresh_patterns(session)
        except Exception:
            logger.exception("local_analytics_task_failed")


async def refresh_analytics_views_locally() -> None:
    async with AsyncSessionLocal() as session:
        try:
            await refresh_materialized_views(session)
        except Exception:
            logger.exception("local_analytics_views_task_failed")
