"""app/workers/cleanup_worker.py — worker wrapper for the retention policy."""
from dataclasses import dataclass
from typing import Optional

from ..core.db_protocol import DatabaseLike
from ..core.logger import get_logger
from ..services.retention_service import RetentionService
from .base_worker import BackgroundWorker

logger = get_logger("workers.cleanup")


@dataclass
class CleanupJob:
    pass  # parameterless trigger — see handler


def build_cleanup_worker(retention_service: RetentionService, db: Optional[DatabaseLike] = None) -> BackgroundWorker:
    def handler(job: CleanupJob) -> None:
        result = retention_service.purge_expired_records()
        logger.info(f"Təmizləmə tamamlandı: {result}")

    return BackgroundWorker("cleanup", handler, db=db, job_class=CleanupJob if db else None)
