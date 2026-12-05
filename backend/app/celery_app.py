"""
celery_app.py — Celery application factory for SurveyGuard.

Workers are started separately:
    celery -A app.celery_app worker -l info

The Presidio containers are external services — no model pre-loading needed
in the worker warm-up.
"""
from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "surveyguard",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.services.anonymization.tasks",
        "app.services.fraud_detection.tasks",
        "app.services.analytics.tasks",
        "app.services.synthetic.tasks",
    ],
)

celery_app.conf.update(
    imports=[
        "app.services.anonymization.tasks",
        "app.services.fraud_detection.tasks",
        "app.services.analytics.tasks",
    ],
    # Reliability settings
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Time limits (seconds)
    task_time_limit=300,
    task_soft_time_limit=240,
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Result expiry — keep results for 1 hour
    result_expires=3600,
)

celery_app.autodiscover_tasks(["app.services.anonymization", "app.services.fraud_detection"])
