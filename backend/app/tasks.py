"""
Celery asynchronous task definitions for background workers.

Theory recap & Architecture:
In the initial development build, ingestion and embedding used FastAPI
BackgroundTasks (in-process). When scaling across multiple worker processes
and nodes, Celery + Redis provides durable distributed task execution that
survives server restarts and balances CPU/I/O load.
"""

import logging

from app.config import settings

logger = logging.getLogger("atlas.tasks")

# Initialize Celery app conditionally
try:
    from celery import Celery

    celery_app = Celery(
        "atlas",
        broker=settings.redis_url if hasattr(settings, "redis_url") else "redis://localhost:6379/0",
        backend=settings.redis_url if hasattr(settings, "redis_url") else "redis://localhost:6379/0",
    )
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
    )
except ImportError:
    celery_app = None  # Celery not installed in current environment


def ingest_repository_task(repo_id: int, github_url: str):
    """Executes the ingest pipeline in a worker process."""
    from app.pipeline import ingest_repository

    logger.info(f"Starting async Celery ingestion for repo {repo_id}")
    ingest_repository(repo_id, github_url)


def embed_repository_task(repo_id: int):
    """Executes the embed pipeline in a worker process."""
    from app.embed_pipeline import embed_repository

    logger.info(f"Starting async Celery embedding for repo {repo_id}")
    embed_repository(repo_id)


# Register tasks if Celery is available
if celery_app is not None:
    ingest_repository_celery = celery_app.task(name="tasks.ingest_repository")(ingest_repository_task)
    embed_repository_celery = celery_app.task(name="tasks.embed_repository")(embed_repository_task)
