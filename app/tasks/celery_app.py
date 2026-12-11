"""Celery application configuration."""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.config import settings

celery_app = Celery(
    "claimshield",
    broker=settings.celery_broker,
    backend=settings.celery_backend,
    include=[
        "app.tasks.document_tasks",
        "app.tasks.ai_tasks",
        "app.tasks.cleanup_tasks",
        "app.tasks.v2_tasks",
        "app.tasks.v3_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=600,
    task_soft_time_limit=540,
    broker_connection_retry_on_startup=True,
    result_expires=60 * 60 * 24,
    task_default_queue="claimshield",
    task_routes={
        "documents.process": {"queue": "claimshield"},
        "letters.generate": {"queue": "claimshield"},
        "maintenance.cleanup": {"queue": "claimshield.maintenance"},
        "court_forms.generate": {"queue": "claimshield.forms"},
        "mail.submit": {"queue": "claimshield.mail"},
        "responses.analyze": {"queue": "claimshield"},
        "analytics.refresh": {"queue": "claimshield.analytics"},
        "analytics.refresh_views": {"queue": "claimshield.analytics"},
    },
    beat_schedule={
        "retention-cleanup": {
            "task": "maintenance.cleanup",
            "schedule": crontab(hour=3, minute=0),
        },
        "analytics-refresh": {
            "task": "analytics.refresh",
            "schedule": crontab(hour=2, minute=0),
        },
        # V3: keep materialized views warm; CONCURRENTLY never blocks reads.
        "materialized-views-refresh": {
            "task": "analytics.refresh_views",
            "schedule": crontab(minute=15),
        },
    },
)
