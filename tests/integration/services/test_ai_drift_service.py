"""tests/integration/services/test_ai_drift_service.py — Phase 2D: AI Model Drift
Detection (ported from the orphaned app/ai/drift/ concept onto the real,
wired CVDetectionEvent/AIModel schema)."""
from datetime import datetime, timedelta, timezone

import pytest

from radar_sistemi.app.exceptions import PermissionDeniedException
from radar_sistemi.app.services.ai_drift_service import DriftStatus

AZT = timezone(timedelta(hours=4))


def _seed_reviewed_events(container, model_id, camera_code="CAM-01", event_type="SEATBELT",
                           start_hours_ago=100, count=10, confidence=90.0, rejected_fraction=0.1):
    """Bir model üçün, `detected_at` DƏQİQ NƏZARƏT OLUNAN sırada, artıq
    BAXILMIŞ (APPROVED/REJECTED) `count` ədəd CVDetectionEvent yaradır.
    `computer_vision_service.submit_detection` və `human_review_service`-i
    BİLƏRƏKDƏN keçib repository-ni birbaşa çağırırıq — drift analizi YALNIZ
    `confidence`/`status`/`detected_at` sütunlarından asılıdır, hüquqi
    nəticə (Violation) ilə maraqlanmır."""
    rejected_count = int(count * rejected_fraction)
    for i in range(count):
        # köhnədən yeniyə doğru yaradırıq ki, DESC LIMIT sorğusu düzgün sırada gəlsin
        detected_at = (datetime.now(AZT) - timedelta(hours=start_hours_ago - i)).isoformat()
        evidence_hash = f"hash-{model_id}-{start_hours_ago}-{i}"
        event_id = container.cv_repository.create_event(
            camera_code, event_type, confidence, evidence_hash,
            ai_model_id=model_id, detected_at=detected_at,
        )
        decision = "REJECTED" if i < rejected_count else "APPROVED"
        container.cv_repository.record_review_decision(event_id, "test.superadmin", decision)


@pytest.fixture
def drift_ready(admin_container):
    admin_container.camera_service.register("test.superadmin", "CAM-01", purpose="ANPR")
    admin_container.authentication_service.create_admin(
        "test.superadmin", "ai1", "Str0ng!Passw0rd#2026", role="AI Administrator"
    )
    model_id = admin_container.ai_model_service.register("ai1", "SeatbeltNet", "1.0", "SEATBELT")
    return admin_container, model_id


def test_insufficient_samples_returns_stable_with_explanation(drift_ready):
    container, model_id = drift_ready
    _seed_reviewed_events(container, model_id, count=5)  # < _MINIMUM_SAMPLES (10)
    report = container.ai_drift_service.analyze("test.superadmin", model_id)
    assert report.status == DriftStatus.STABLE
    assert report.sample_count == 5
    assert "Insufficient reviewed events" in report.message


def test_stable_model_reports_stable(drift_ready):
    """Baseline VƏ recent pəncərələr OXŞAR confidence/rədd nisbətinə malikdirsə,
    STABLE nəticəsi gözlənilir."""
    container, model_id = drift_ready
    # baseline pəncərə (köhnə 10): confidence ~90, 10% rədd
    _seed_reviewed_events(container, model_id, start_hours_ago=100, count=10,
                           confidence=90.0, rejected_fraction=0.1)
    # recent pəncərə (yeni 10): demək olar EYNİ göstəricilər
    _seed_reviewed_events(container, model_id, start_hours_ago=50, count=10,
                           confidence=91.0, rejected_fraction=0.1)

    report = container.ai_drift_service.analyze("test.superadmin", model_id, window_size=10)
    assert report.status == DriftStatus.STABLE
    assert report.sample_count == 20


def test_drifted_model_reports_drift(drift_ready):
    """Recent pəncərədə confidence KƏSKİN aşağı düşür VƏ rədd nisbəti KƏSKİN
    yüksəlir -> DRIFT gözlənilir."""
    container, model_id = drift_ready
    # baseline (köhnə): yüksək confidence, aşağı rədd nisbəti
    _seed_reviewed_events(container, model_id, start_hours_ago=100, count=10,
                           confidence=95.0, rejected_fraction=0.1)
    # recent (yeni): xeyli aşağı confidence, xeyli yüksək rədd nisbəti
    _seed_reviewed_events(container, model_id, start_hours_ago=50, count=10,
                           confidence=55.0, rejected_fraction=0.8)

    report = container.ai_drift_service.analyze("test.superadmin", model_id, window_size=10)
    assert report.status == DriftStatus.DRIFT
    assert report.confidence_drift >= 0.10 or report.accuracy_drift >= 0.10
    assert "re-evaluation of the model" in report.message


def test_warning_level_drift_is_distinguished_from_stable_and_drift(drift_ready):
    """Kiçik, lakin STABLE həddindən böyük bir dəyişiklik WARNING verməlidir
    (nə tam sabit, nə də ciddi drift)."""
    container, model_id = drift_ready
    _seed_reviewed_events(container, model_id, start_hours_ago=100, count=10,
                           confidence=95.0, rejected_fraction=0.1)
    # ~7 faiz bal fərqi -> WARNING həddini (0.05) keçir, DRIFT həddini (0.10) keçmir
    _seed_reviewed_events(container, model_id, start_hours_ago=50, count=10,
                           confidence=88.0, rejected_fraction=0.1)

    report = container.ai_drift_service.analyze("test.superadmin", model_id, window_size=10)
    assert report.status == DriftStatus.WARNING


def test_analyze_rejected_without_permission(drift_ready):
    container, model_id = drift_ready
    _seed_reviewed_events(container, model_id, count=10)
    container.authentication_service.create_admin(
        "test.superadmin", "ro3", "Str0ng!Passw0rd#2026", role="ReadOnly"
    )
    with pytest.raises(PermissionDeniedException):
        container.ai_drift_service.analyze("ro3", model_id)


def test_analyze_is_audited(drift_ready):
    container, model_id = drift_ready
    _seed_reviewed_events(container, model_id, count=10)
    container.ai_drift_service.analyze("test.superadmin", model_id)
    audit_rows = container.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action = 'ai_drift_analyzed'", ("test.superadmin",)
    ).fetchall()
    assert len(audit_rows) == 1
    assert f"model_id={model_id}" in audit_rows[0]["details"]
