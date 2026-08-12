"""tests/integration/national_platform/test_data_governance.py — Data Dictionary /
Catalog / Quality / KMS rotation."""
from datetime import datetime

from radar_sistemi.app.utils.datetime_utils import AZT


def test_data_dictionary_covers_all_tables(admin_container):
    md = admin_container.data_governance_service.generate_data_dictionary_markdown()
    assert "## Violation" in md
    assert "## Radar" in md
    assert "## Camera" in md
    assert "Foreign Keys" in md


def test_catalog_entry_roundtrip(admin_container):
    admin_container.data_governance_service.register_catalog_entry(
        "test.superadmin", "Violation", "Pozuntu qeydləri", "Hüquqi pozuntu tarixçəsi",
        "DYP", "RESTRICTED",
    )
    catalog = admin_container.data_governance_service.list_catalog()
    assert any(c["table_name"] == "Violation" for c in catalog)


def test_quality_check_detects_logical_contradiction(admin_container):
    admin_container.db.execute(
        """INSERT INTO Violation (plate, violation_type, occurred_at, created_at, fine_amount, law_code, status, hash)
           VALUES ('77 XY 777', 'instant_speed', ?, ?, 50.0, NULL, 'ACTIVE', 'h1')""",
        (datetime.now(AZT).isoformat(), datetime.now(AZT).isoformat()),
    )
    issues = admin_container.data_governance_service.run_quality_checks()
    assert any(i["type"] == "LOGICAL_CONTRADICTION" for i in issues)
    open_issues = admin_container.data_governance_service.list_open_issues("Violation")
    assert len(open_issues) >= 1


def test_quality_check_detects_low_ocr_confidence(admin_container):
    road_id = admin_container.road_repository.add_road("Test Road")
    from radar_sistemi.app.models.entities import RadarEntity
    admin_container.radar_repository.upsert(RadarEntity(radar_code="RADAR-DQ", road_id=road_id, sequence_no=1, speed_limit=90))
    admin_container.db.execute(
        "INSERT INTO VehiclePass (plate, radar_code, ts, instant_speed) VALUES (?, ?, ?, ?)",
        ("77 XY 777", "RADAR-DQ", datetime.now(AZT).isoformat(), 50),
    )
    pass_id = admin_container.db.execute("SELECT id FROM VehiclePass ORDER BY id DESC LIMIT 1").fetchone()["id"]
    admin_container.db.execute(
        "INSERT INTO OCRResult (vehicle_pass_id, recognized_plate, confidence, processed_at) VALUES (?, ?, ?, ?)",
        (pass_id, "77 XY 777", 30.0, datetime.now(AZT).isoformat()),
    )
    issues = admin_container.data_governance_service.run_quality_checks()
    assert any(i["type"] == "LOW_OCR_CONFIDENCE" for i in issues)


def test_resolve_issue(admin_container):
    admin_container.db.execute(
        """INSERT INTO Violation (plate, violation_type, occurred_at, created_at, fine_amount, law_code, status, hash)
           VALUES ('55 CD 555', 'instant_speed', ?, ?, 50.0, NULL, 'ACTIVE', 'h2')""",
        (datetime.now(AZT).isoformat(), datetime.now(AZT).isoformat()),
    )
    admin_container.data_governance_service.run_quality_checks()
    open_before = admin_container.data_governance_service.list_open_issues()
    assert len(open_before) >= 1
    admin_container.data_governance_service.resolve_issue("test.superadmin", open_before[0]["id"])
    assert all(i["id"] != open_before[0]["id"] for i in admin_container.data_governance_service.list_open_issues())


def test_key_rotation_logged(admin_container):
    admin_container.data_governance_service.record_key_rotation("test.superadmin", "ENCRYPTION", "old_fp", "new_fp")
    history = admin_container.data_governance_service.get_rotation_history("ENCRYPTION")
    assert len(history) == 1
    assert history[0]["new_key_fingerprint"] == "new_fp"


def test_rotate_signing_key_actually_rotates_and_logs(admin_container):
    """Production-hardening pass (Phase 8): ƏVVƏLLƏR `record_key_rotation`
    YALNIZ metadata loqlayırdı — HEÇ BİR həqiqi açar dəyişikliyi yox idi.
    `rotate_signing_key()` İNDİ real `RotatingSigningKeyRegistry`-i
    fırladır VƏ auditə yazır."""
    registry = admin_container.signing_adapter
    old_key_id = registry.current_key_id
    old_signature = admin_container.evidence_service.sign("some-evidence-hash")

    new_key_id = admin_container.data_governance_service.rotate_signing_key(
        "test.superadmin", "evidence_signing"
    )

    assert new_key_id != old_key_id
    assert registry.current_key_id == new_key_id

    # Köhnə imza HƏLƏ DƏ doğrulana bilir (bax evidence-integrity-roadmap.md §4).
    assert admin_container.evidence_service.verify_signature("some-evidence-hash", old_signature) is True

    # Rotasiya tarixçəyə YAZILIB.
    history = admin_container.data_governance_service.get_rotation_history("evidence_signing")
    assert len(history) == 1


def test_rotate_signing_key_requires_permission(container):
    """RBAC-siz aktyor açar-fırlanmasını TETİKLƏYƏ BİLMƏMƏLİDİR."""
    from radar_sistemi.app.exceptions import PermissionDeniedException

    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "readonly.user", "Str0ng!Passw0rd#2026", role="ReadOnly")
    import pytest
    with pytest.raises(PermissionDeniedException):
        container.data_governance_service.rotate_signing_key("readonly.user", "evidence_signing")


def test_rotate_signing_key_rejects_unknown_purpose(admin_container):
    import pytest
    with pytest.raises(ValueError, match="Unknown key_purpose"):
        admin_container.data_governance_service.rotate_signing_key("test.superadmin", "not_a_real_purpose")
