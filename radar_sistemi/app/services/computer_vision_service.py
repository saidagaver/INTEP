"""
app/services/computer_vision_service.py — v5.2 (VOLUME I §1.5-1.9): Computer
Vision Platform — models the DATA PIPELINE (detection -> evidence package
-> human review).

IMPORTANT HONESTY NOTE: this is NOT an ACTUAL Computer Vision/AI model. Real
image processing (plate recognition, seatbelt/phone detection, etc.)
requires a model trained on thousands of labeled samples — this is not a
coding task (see the time estimate discussion earlier in the conversation).
This service ONLY models the pipeline correctly: the caller (in a real
system — the camera + inference server) already passes `event_type` and
`confidence` as COMPUTED values; this service accepts THEM and APPLIES the
**AI Decision Policy** (§1.6): no CV event can transition to a legal
outcome automatically — ONLY after human (operator, and supervisor when
required) confirmation.
"""
from typing import List, Optional

from ..core.events import EventBus
from ..exceptions import ValidationException
from ..models.national_entities import CVDetectionEventEntity
from ..utils.datetime_utils import now_azt
from ..utils.hash_utils import sha256_hex
from .audit_service import AuditService
from .camera_service import CameraService

# AI Decision Policy (§1.6): FOR these event types the system can NEVER
# generate an automatic legal outcome — human review is MANDATORY.
NEVER_AUTO_DECIDE_TYPES = {
    "SEATBELT", "PHONE_USE", "DRIVER_DISTRACTION", "WRONG_WAY", "STOPPED_VEHICLE",
    "ACCIDENT_LIKELY", "ROAD_BLOCKED", "FIRE_SMOKE", "SUSPICIOUS_BEHAVIOR", "FAKE_PLATE_SUSPECTED",
}


class ComputerVisionService:
    def __init__(self, cv_repository, camera_service: CameraService, audit_service: AuditService,
                 event_bus: Optional[EventBus] = None):
        self.cv_repository = cv_repository
        self.camera_service = camera_service
        self.audit_service = audit_service
        self.event_bus = event_bus

    def submit_detection(self, camera_code: str, event_type: str, confidence: float,
                          plate_candidate: Optional[str] = None,
                          ai_model_id: Optional[int] = None) -> int:
        """Accepts a DETECTION result coming from the camera (in a real
        system: from the inference server). NEVER creates a Violation
        directly (see the module-level AI Decision Policy comment) — it
        ONLY creates an event with `PENDING_REVIEW` status."""
        if event_type not in NEVER_AUTO_DECIDE_TYPES:
            raise ValidationException("event_type", "naməlum CV hadisə növü", event_type)
        self.camera_service.assert_operational(camera_code)

        evidence_hash = sha256_hex(camera_code, event_type, plate_candidate, confidence,
                                    now_azt().isoformat())
        event_id = self.cv_repository.create_event(
            camera_code, event_type, confidence, evidence_hash, plate_candidate, ai_model_id,
        )
        self.audit_service.log("system", "cv_detection_submitted",
                                f"camera={camera_code} type={event_type} confidence={confidence}")
        return event_id

    def list_pending_review(self) -> List[CVDetectionEventEntity]:
        return self.cv_repository.list_pending_review()

    def get(self, event_id: int) -> Optional[CVDetectionEventEntity]:
        return self.cv_repository.get_by_id(event_id)
