"""tests/integration/national_platform/test_camera_and_cv_pipeline.py — Camera
Management + Computer Vision + Human Review + AI Decision Policy + Four-Eyes."""
import pytest

from radar_sistemi.app.exceptions import CameraOfflineException, PermissionDeniedException, ValidationException
from radar_sistemi.app.services.human_review_service import FourEyesViolationException


@pytest.fixture
def cv_ready(admin_container):
    admin_container.camera_service.register("test.superadmin", "CAM-01", purpose="ANPR")
    return admin_container


def test_camera_register_and_status(cv_ready):
    camera = cv_ready.camera_repository.get_by_code("CAM-01")
    assert camera.is_operational is True
    cv_ready.camera_service.set_status("test.superadmin", "CAM-01", "OFFLINE")
    assert cv_ready.camera_repository.get_by_code("CAM-01").is_operational is False


def test_camera_register_requires_permission(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "ro1", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.camera_service.register("ro1", "CAM-99")


def test_submit_detection_rejects_unknown_event_type(cv_ready):
    with pytest.raises(ValidationException):
        cv_ready.computer_vision_service.submit_detection("CAM-01", "UNKNOWN_TYPE", 90.0)


def test_submit_detection_rejects_offline_camera(cv_ready):
    cv_ready.camera_service.set_status("test.superadmin", "CAM-01", "OFFLINE")
    with pytest.raises(CameraOfflineException):
        cv_ready.computer_vision_service.submit_detection("CAM-01", "SEATBELT", 90.0)


def test_non_critical_event_finalizes_after_single_operator_approval(cv_ready):
    cv_ready.law_service.seed_if_absent("IXM-SEATBELT", "400", "d", 40.0, 0, "2020-01-01T00:00:00+04:00")
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "SEATBELT", 92.0, plate_candidate="77 XY 777")
    cv_ready.human_review_service.record_operator_decision("test.superadmin", event_id, "APPROVED")
    event = cv_ready.cv_repository.get_by_id(event_id)
    assert event.status == "APPROVED"
    assert event.violation_id is not None


def test_rejected_event_never_creates_violation_and_logs_feedback(cv_ready):
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "PHONE_USE", 40.0)
    cv_ready.human_review_service.record_operator_decision("test.superadmin", event_id, "REJECTED", "yanlış")
    event = cv_ready.cv_repository.get_by_id(event_id)
    assert event.status == "REJECTED"
    assert event.violation_id is None
    feedback = cv_ready.db.execute(
        "SELECT * FROM AIFeedbackRecord WHERE cv_detection_event_id = ?", (event_id,)
    ).fetchall()
    assert len(feedback) == 1


def test_critical_event_requires_supervisor_after_operator(cv_ready):
    cv_ready.law_service.seed_if_absent("IXM-FAKEPLATE", "401", "d", 500.0, 3, "2020-01-01T00:00:00+04:00")
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "FAKE_PLATE_SUSPECTED", 88.0,
                                                                   plate_candidate="99 ZZ 999")
    cv_ready.human_review_service.record_operator_decision("test.superadmin", event_id, "APPROVED")
    event = cv_ready.cv_repository.get_by_id(event_id)
    assert event.status == "APPROVED"
    assert event.violation_id is None  # four-eyes gözlənilir — HƏLƏ Violation yoxdur


def test_four_eyes_blocks_same_person_as_supervisor(cv_ready):
    cv_ready.law_service.seed_if_absent("IXM-FAKEPLATE", "401", "d", 500.0, 3, "2020-01-01T00:00:00+04:00")
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "FAKE_PLATE_SUSPECTED", 88.0)
    cv_ready.human_review_service.record_operator_decision("test.superadmin", event_id, "APPROVED")
    with pytest.raises(FourEyesViolationException):
        cv_ready.human_review_service.supervisor_approve("test.superadmin", event_id)


def test_four_eyes_allows_different_supervisor(cv_ready):
    cv_ready.law_service.seed_if_absent("IXM-FAKEPLATE", "401", "d", 500.0, 3, "2020-01-01T00:00:00+04:00")
    cv_ready.authentication_service.create_admin("test.superadmin", "sup1", "Str0ng!Passw0rd#2026", role="Supervisor")
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "FAKE_PLATE_SUSPECTED", 88.0)
    cv_ready.human_review_service.record_operator_decision("test.superadmin", event_id, "APPROVED")
    cv_ready.human_review_service.supervisor_approve("sup1", event_id, "təsdiq")
    event = cv_ready.cv_repository.get_by_id(event_id)
    assert event.violation_id is not None


def test_escalate_rejected_without_permission(cv_ready):
    """P0-3: HumanReviewService.escalate mütləq CAN_REVIEW_CV_EVENT tələb etməlidir."""
    cv_ready.authentication_service.create_admin("test.superadmin", "ro2", "Str0ng!Passw0rd#2026", role="ReadOnly")
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "SEATBELT", 92.0)
    with pytest.raises(PermissionDeniedException):
        cv_ready.human_review_service.escalate("ro2", event_id, "şübhəli görüntü")


def test_escalate_succeeds_for_operator_and_is_audited(cv_ready):
    """P0-3: CAN_REVIEW_CV_EVENT icazəsinə malik operator escalate edə bilməli
    və əməliyyat AuditLog-a yazılmalıdır."""
    event_id = cv_ready.computer_vision_service.submit_detection("CAM-01", "SEATBELT", 92.0)
    cv_ready.human_review_service.escalate("test.superadmin", event_id, "şübhəli görüntü")
    audit_rows = cv_ready.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action = 'cv_event_escalated'", ("test.superadmin",)
    ).fetchall()
    assert len(audit_rows) == 1
    assert "şübhəli görüntü" in audit_rows[0]["details"]
