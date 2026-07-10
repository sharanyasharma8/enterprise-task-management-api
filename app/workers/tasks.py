"""Background jobs executed by Celery workers."""
import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger("app.workers")


@celery_app.task(name="tasks.send_task_assignment_notification", bind=True, max_retries=3)
def send_task_assignment_notification(self, task_id: str, assignee_id: str) -> dict:
    """Notify a user that a task has been assigned to them.

    This is a mocked notification (logged only) since no external email or
    push-notification provider is configured in this project. Real
    deployments would replace the body of this function with a call to an
    email/SMS/push provider.
    """
    logger.info(
        "task_assignment_notification",
        extra={"task_id": task_id, "assignee_id": assignee_id},
    )
    return {"task_id": task_id, "assignee_id": assignee_id, "notified": True}


@celery_app.task(name="tasks.purge_expired_refresh_tokens")
def purge_expired_refresh_tokens() -> dict:
    """Periodic maintenance job: delete refresh tokens past their expiry.

    Runs synchronously against the database using a dedicated sync engine
    since Celery workers in this project do not run an asyncio event loop.
    """
    from datetime import datetime, timezone

    from sqlalchemy import create_engine, delete
    from sqlalchemy.orm import Session

    from app.core.config import settings
    from app.models.user import RefreshToken

    sync_url = settings.sync_database_url
    engine = create_engine(sync_url)
    deleted_count = 0
    with Session(engine) as session:
        stmt = delete(RefreshToken).where(RefreshToken.expires_at < datetime.now(timezone.utc))
        result = session.execute(stmt)
        deleted_count = result.rowcount or 0
        session.commit()
    engine.dispose()

    logger.info("purge_expired_refresh_tokens", extra={"deleted_count": deleted_count})
    return {"deleted_count": deleted_count}


@celery_app.task(name="tasks.generate_project_activity_digest")
def generate_project_activity_digest(project_id: str) -> dict:
    """Placeholder-free example of a heavier periodic aggregation job.

    Computes a simple count of tasks by status for the given project and
    logs it. Demonstrates how reporting-style jobs are structured using a
    synchronous engine inside a Celery worker.
    """
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import Session

    from app.core.config import settings
    from app.models.task import Task

    sync_url = settings.sync_database_url
    engine = create_engine(sync_url)
    with Session(engine) as session:
        stmt = (
            select(Task.status, func.count())
            .where(Task.project_id == project_id)
            .group_by(Task.status)
        )
        rows = session.execute(stmt).all()
        summary = {status.value: count for status, count in rows}
    engine.dispose()

    logger.info("project_activity_digest", extra={"project_id": project_id, "summary": summary})
    return {"project_id": project_id, "summary": summary}
