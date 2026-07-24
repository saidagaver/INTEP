"""app/workers/image_processing_worker.py — performs OCR/hash processing
asynchronously (processing of the raw image coming from the radar can be
delayed — the main `process_pass` flow does NOT have to wait for this;
see `TrafficProcessingService`, which already RECEIVES the OCR result
synchronously; this worker is intended for FUTURE use, to EXTRACT OCR
from the raw image file)."""
from dataclasses import dataclass
from typing import Optional

from ..core.db_protocol import DatabaseLike
from ..core.logger import get_logger
from ..services.evidence_service import EvidenceService
from ..services.ocr_service import OCRService
from .base_worker import BackgroundWorker

logger = get_logger("workers.image_processing")


@dataclass
class ImageProcessingJob:
    vehicle_pass_id: int
    raw_ocr_text: str


def build_image_processing_worker(ocr_service: OCRService,
                                   evidence_service: Optional[EvidenceService] = None,
                                   db: Optional[DatabaseLike] = None) -> BackgroundWorker:
    def handler(job: ImageProcessingJob) -> None:
        candidates = ocr_service.generate_candidates(job.raw_ocr_text)
        best = ocr_service.resolve_best_candidate(candidates) if candidates else None
        logger.info(f"vehicle_pass_id={job.vehicle_pass_id} best_candidate={best}")
        # Phase 1 audit finding: PREVIOUSLY `best` was ONLY LOGGED, never
        # WRITTEN ANYWHERE — the computed OCR result was lost at the
        # final step. Now (if evidence_service/db are provided) it is
        # written to `OCRResult` — the SAME table/method that the
        # synchronous `TrafficProcessingService` flow already uses (see
        # `EvidenceService.save_ocr_result`).
        if best is not None and evidence_service is not None and db is not None:
            with db.transaction() as conn:
                evidence_service.save_ocr_result(conn, job.vehicle_pass_id, best, None, candidates)

    return BackgroundWorker("image_processing", handler, db=db, job_class=ImageProcessingJob if db else None)
