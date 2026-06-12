from celery import Celery
from shared.config import settings

celery_app = Celery(
    "knowledge_processing",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["rag_pipeline.tasks"]
)

# Configuration overrides
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_time_limit=600,
    task_soft_time_limit=540,
)
