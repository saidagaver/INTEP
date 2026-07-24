"""
app/workers/archive_worker.py — v5 (§19 Archive).

Phase 1 audit finding: this worker PREVIOUSLY only LOGGED the INTENT
"this record should be archived", without writing any DATA ("fake
archiving"). Now, if `object_storage` (see `core/object_storage.py`) is
provided, it ACTUALLY WRITES the ARCHIVE METADATA RECORD
(entity_type/entity_id/photo_path/timestamp) to a real storage backend
(default: local disk, `LocalFilesystemObjectStorage`).

NOTE: in this prototype, the raw photo BYTES do NOT exist anywhere (there
is no upload flow) — what gets archived is NOT the photo FILE ITSELF but
a structured record of the FACT that "this piece of evidence has been
archived". For a real S3/MinIO integration, it is enough to write a new
backend implementing the `ObjectStorage` interface in
`core/object_storage.py` — the worker ITSELF does not need to change
(see the module docstring).
"""
import json
from dataclasses import dataclass
from typing import Optional

from ..core.db_protocol import DatabaseLike
from ..core.logger import get_logger
from ..core.object_storage import ObjectStorage
from ..utils.datetime_utils import now_azt
from .base_worker import BackgroundWorker

logger = get_logger("workers.archive")


@dataclass
class ArchiveJob:
    entity_type: str
    entity_id: int
    photo_path: str


def build_archive_worker(object_storage: Optional[ObjectStorage] = None,
                          db: Optional[DatabaseLike] = None) -> BackgroundWorker:
    def handler(job: ArchiveJob) -> None:
        if object_storage is None:
            logger.info(f"[STUB ARCHIVE] {job.entity_type}#{job.entity_id} -> {job.photo_path} "
                        f"(object_storage konfiqurasiya olunmayıb)")
            return
        record = {
            "entity_type": job.entity_type, "entity_id": job.entity_id,
            "photo_path": job.photo_path, "archived_at": now_azt().isoformat(),
        }
        key = f"archive/{job.entity_type}/{job.entity_id}.json"
        uri = object_storage.put(key, json.dumps(record).encode("utf-8"))
        logger.info(f"Arxivləşdirildi: {job.entity_type}#{job.entity_id} -> {uri}")

    return BackgroundWorker("archive", handler, db=db, job_class=ArchiveJob if db else None)
