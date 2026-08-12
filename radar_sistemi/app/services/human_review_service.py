"""
app/services/human_review_service.py — v5.2 (VOLUME I §1.6-1.9): Human
Review Workflow. FINALIZES the `PENDING_REVIEW` events created by
`ComputerVisionService.submit_detection()` via a human (operator, plus
supervisor when required) decision.

**AI Decision Policy** (§1.6, REPEATED emphasis): no CVDetectionEvent is
converted to a Violation automatically. ONLY this service's
`record_operator_decision()`/`supervisor_approve()` methods (RBAC-
protected operations invoked by a real human) can create a `Violation`.

**Four-Eyes (Separation of Duties)**: for `CRITICAL_EVENT_TYPES`, operator
approval is NOT SUFFICIENT — approval by an ADDITIONAL, DIFFERENT person
(Supervisor) is also required. The supervisor CANNOT be the SAME person
as the operator.
"""
from datetime import datetime

from ..exceptions import AppException
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService
from .fine_service import FineService

# These event types require approval not only from the operator but also
# from a supervisor — cases where the outcome could be more severe.
CRITICAL_EVENT_TYPES = {"ACCIDENT_LIKELY", "FAKE_PLATE_SUSPECTED", "FIRE_SMOKE", "ROAD_BLOCKED"}

# Illustrative CV-event -> law article mapping (OFFICIAL CONFIRMATION IS
# REQUIRED — same note as in law_data.py).
EVENT_TYPE_TO_LAW_CODE = {
    "SEATBELT": "IXM-SEATBELT",
    "PHONE_USE": "IXM-PHONE",
    "WRONG_WAY": "IXM-WRONGWAY",
    "DRIVER_DISTRACTION": "IXM-DISTRACTION",
    "FAKE_PLATE_SUSPECTED": "IXM-FAKEPLATE",
}


class FourEyesViolationException(AppException):
    default_error_code = "FOUR_EYES_VIOLATION"
    default_http_status = 409

    def __init__(self):
        super().__init__("Supervisor cannot be the SAME person as the operator (Separation of Duties)")


class HumanReviewService:
    def __init__(self, cv_repository, fine_service: FineService,
                 authorization_service: AuthorizationService, audit_service: AuditService):
        self.cv_repository = cv_repository
        self.fine_service = fine_service
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_REVIEW_CV_EVENT")
    def record_operator_decision(self, actor_username: str, event_id: int, decision: str,
                                  notes: str = "") -> None:
        if decision not in ("APPROVED", "REJECTED"):
            raise ValueError("decision must be 'APPROVED' or 'REJECTED'")

        event = self.cv_repository.get_by_id(event_id)
        self.cv_repository.record_review_decision(event_id, actor_username, decision)
        self.audit_service.log(actor_username, "cv_event_operator_decision",
                                f"event_id={event_id} decision={decision}: {notes}")

        if decision == "REJECTED":
            self.cv_repository.add_feedback(event_id, event.event_type, None, actor_username)
            self.audit_service.log(actor_username, "ai_feedback_recorded",
                                    f"event_id={event_id} original={event.event_type}")
            return

        if event.event_type in CRITICAL_EVENT_TYPES:
            # Four-eyes required — Violation is NOT CREATED NOW, awaiting supervisor.
            return

        self._finalize_to_violation(event_id)

    @require_permission("CAN_APPROVE_CV_EVENT")
    def supervisor_approve(self, actor_username: str, event_id: int, notes: str = "") -> None:
        event = self.cv_repository.get_by_id(event_id)
        if event.reviewed_by == actor_username:
            raise FourEyesViolationException()

        self.cv_repository.record_supervisor_approval(event_id, actor_username)
        self.audit_service.log(actor_username, "cv_event_supervisor_approved",
                                f"event_id={event_id}: {notes}")
        self._finalize_to_violation(event_id)

    @require_permission("CAN_REVIEW_CV_EVENT")
    def escalate(self, actor_username: str, event_id: int, reason: str) -> None:
        self.cv_repository.escalate(event_id)
        self.audit_service.log(actor_username, "cv_event_escalated", f"event_id={event_id}: {reason}")

    def _finalize_to_violation(self, event_id: int) -> None:
        event = self.cv_repository.get_by_id(event_id)
        law_code = EVENT_TYPE_TO_LAW_CODE.get(event.event_type)
        occurred_at = datetime.fromisoformat(event.detected_at)
        violation_id = self.fine_service.create_violation(
            plate=event.plate_candidate or "UNKNOWN", violation_type=event.event_type.lower(),
            radar_from=None, radar_to=None, distance_km=None, duration_sec=None,
            measured_speed=None, limit_used=None, law_code=law_code, photo_path=None,
            occurred_at=occurred_at,
        )
        self.cv_repository.link_violation(event_id, violation_id)
