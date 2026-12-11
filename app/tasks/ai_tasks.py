"""Celery tasks for demand-letter generation."""

from __future__ import annotations

import uuid

from app.models.enums import LetterTone
from app.services.ai_service import generate_demand_letter, generate_letter_failure_audit
from app.tasks.celery_app import celery_app
from app.tasks.session import run_task
from app.utils.logger import get_logger

logger = get_logger(__name__)


@celery_app.task(
    bind=True,
    name="letters.generate",
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=180,
    retry_jitter=True,
)
def generate_letter_task(self, case_id: str, tone: str, version: int) -> dict:
    parsed_case_id = uuid.UUID(case_id)
    parsed_tone = LetterTone(tone)

    async def work(session):
        try:
            letter = await generate_demand_letter(
                session, parsed_case_id, tone=parsed_tone, version=version
            )
            return {"letter_id": str(letter.id), "version": letter.version}
        except Exception as exc:
            await session.rollback()
            await generate_letter_failure_audit(
                session, parsed_case_id, str(exc), version=version
            )
            raise

    try:
        return run_task(work)
    except Exception as exc:
        logger.warning(
            "letter_task_retry",
            case_id=case_id,
            version=version,
            attempt=self.request.retries + 1,
            error=str(exc),
        )
        raise self.retry(exc=exc)
