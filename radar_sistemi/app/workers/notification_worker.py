"""app/workers/notification_worker.py — sends notifications asynchronously (on a separate thread)."""
from dataclasses import dataclass
from typing import Optional

from ..core.db_protocol import DatabaseLike
from ..services.notification_service import NotificationService
from .base_worker import BackgroundWorker


@dataclass
class NotificationJob:
    channel: str
    recipient: str
    message: str
    subject: Optional[str] = None


def build_notification_worker(notification_service: NotificationService,
                               db: Optional[DatabaseLike] = None) -> BackgroundWorker:
    def handler(job: NotificationJob) -> None:
        notification_service.send_with_retry(job.channel, job.recipient, job.message, job.subject)

    return BackgroundWorker("notification", handler, db=db, job_class=NotificationJob if db else None)
