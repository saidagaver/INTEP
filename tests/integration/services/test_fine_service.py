"""tests/integration/services/test_fine_service.py — Rule Engine (Dynamic Rule/Repeat
Offender/Discount/Exemption/Appeals)."""
from datetime import datetime

import pytest

from radar_sistemi.app.exceptions import PermissionDeniedException
from radar_sistemi.app.utils.datetime_utils import AZT


def _seed_law(container):
    container.law_service.seed_if_absent("IXM-328.1", "328.1", "desc", 30.0, 0, "2020-01-01T00:00:00+04:00")


def test_dynamic_rule_uses_law_effective_at_occurrence(container):
    _seed_law(container)
    old_ts = datetime(2026, 1, 1, tzinfo=AZT)
    fine, points, exempt, notes = container.fine_service.calculate_fine("77 XY 777", "IXM-328.1", old_ts)
    assert fine == pytest.approx(30.0 * 0.9)  # ilk pozuntu endirimi ilə (aşağıya bax)
    assert exempt is False


def test_whitelist_exemption_zeroes_fine(container):
    _seed_law(container)
    container.whitelist_repository.add("10 AA 001", "dövlət nişanı")
    fine, points, exempt, notes = container.fine_service.calculate_fine(
        "10 AA 001", "IXM-328.1", datetime(2026, 1, 1, tzinfo=AZT)
    )
    assert exempt is True
    assert fine == 0.0


def test_explicit_exempt_reason_zeroes_fine(container):
    _seed_law(container)
    fine, points, exempt, notes = container.fine_service.calculate_fine(
        "99 ZZ 999", "IXM-328.1", datetime(2026, 1, 1, tzinfo=AZT), exempt_reason="EMERGENCY"
    )
    assert exempt is True
    assert fine == 0.0


def test_repeat_offender_surcharge_increases_fine(container):
    _seed_law(container)
    ts = datetime(2026, 6, 1, tzinfo=AZT)
    # 3 əvvəlki AKTİV pozuntu simulyasiyası
    for i in range(3):
        container.fine_service.create_violation(
            "55 CD 555", "instant_speed", None, None, 0.0, 0.0, 100.0, 90.0,
            "IXM-328.1", None, occurred_at=datetime(2026, 1, i + 1, tzinfo=AZT),
        )
    fine, points, exempt, notes = container.fine_service.calculate_fine("55 CD 555", "IXM-328.1", ts)
    assert fine > 30.0  # surcharge tətbiq olunub, endirim YOX (artıq ilk pozuntu deyil)
    assert any("surcharge" in n for n in notes)


def test_first_offense_discount_applies_when_no_prior_violations(container):
    _seed_law(container)
    fine, points, exempt, notes = container.fine_service.calculate_fine(
        "01 FF 001", "IXM-328.1", datetime(2026, 1, 1, tzinfo=AZT)
    )
    assert fine < 30.0
    assert any("discount" in n for n in notes)


def test_appeal_review_cancel_lifecycle_requires_permission(admin_container):
    admin = "test.superadmin"
    _seed_law(admin_container)
    vid = admin_container.fine_service.create_violation(
        "77 XY 777", "instant_speed", None, None, 0.0, 0.0, 100.0, 90.0,
        "IXM-328.1", None, occurred_at=datetime(2026, 1, 1, tzinfo=AZT),
    )
    admin_container.fine_service.file_appeal(admin, vid, "sürücü etiraz edir")
    assert admin_container.violation_repository.get_by_id(vid).status == "APPEALED"

    admin_container.fine_service.review_violation(admin, vid, "UPHELD", "sübut kifayətdir")
    assert admin_container.violation_repository.get_by_id(vid).status == "ACTIVE"
    assert admin_container.violation_repository.get_by_id(vid).decision == "UPHELD"

    admin_container.fine_service.cancel_violation(admin, vid, "texniki xəta")
    assert admin_container.violation_repository.get_by_id(vid).status == "CANCELLED"


def test_review_violation_rejected_without_permission(container):
    _seed_law(container)
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "readonly.user", "Str0ng!Passw0rd#2026", role="ReadOnly")
    vid = container.fine_service.create_violation(
        "77 XY 777", "instant_speed", None, None, 0.0, 0.0, 100.0, 90.0,
        "IXM-328.1", None, occurred_at=datetime(2026, 1, 1, tzinfo=AZT),
    )
    with pytest.raises(PermissionDeniedException):
        container.fine_service.review_violation("readonly.user", vid, "UPHELD")


def test_mark_paid_rejected_without_permission(container):
    """P0-2: FineService.mark_paid mütləq CAN_MARK_VIOLATION_PAID tələb etməlidir —
    heç bir icazəsi olmayan aktyor pozuntunu ÖDƏNİLMİŞ kimi qeyd edə bilməməlidir."""
    _seed_law(container)
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "readonly.user", "Str0ng!Passw0rd#2026", role="ReadOnly")
    vid = container.fine_service.create_violation(
        "77 XY 777", "instant_speed", None, None, 0.0, 0.0, 100.0, 90.0,
        "IXM-328.1", None, occurred_at=datetime(2026, 1, 1, tzinfo=AZT),
    )
    with pytest.raises(PermissionDeniedException):
        container.fine_service.mark_paid("readonly.user", vid)
    # icazə rədd edildikdə status DƏYİŞMƏMƏLİDİR
    assert container.violation_repository.get_by_id(vid).status == "ACTIVE"


def test_mark_paid_succeeds_for_police_role_and_is_audited(container):
    """P0-2: Police rolu (violation lifecycle-ın sahibi) CAN_MARK_VIOLATION_PAID
    icazəsinə malikdir və mark_paid uğurla işləyib AuditLog-a yazılmalıdır."""
    _seed_law(container)
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "officer.aliyev", "Str0ng!Passw0rd#2026", role="Police")
    vid = container.fine_service.create_violation(
        "77 XY 777", "instant_speed", None, None, 0.0, 0.0, 100.0, 90.0,
        "IXM-328.1", None, occurred_at=datetime(2026, 1, 1, tzinfo=AZT),
    )
    container.fine_service.mark_paid("officer.aliyev", vid)
    assert container.violation_repository.get_by_id(vid).status == "PAID"

    audit_rows = container.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action = 'mark_paid'", ("officer.aliyev",)
    ).fetchall()
    assert len(audit_rows) == 1
    assert audit_rows[0]["before_value"] == "ACTIVE"
    assert audit_rows[0]["after_value"] == "PAID"


def test_mark_paid_succeeds_for_superadmin(admin_container):
    """Mövcud SuperAdmin axını qırılmamalıdır — SuperAdmin bütün icazələrə malikdir."""
    admin = "test.superadmin"
    _seed_law(admin_container)
    vid = admin_container.fine_service.create_violation(
        "77 XY 777", "instant_speed", None, None, 0.0, 0.0, 100.0, 90.0,
        "IXM-328.1", None, occurred_at=datetime(2026, 1, 1, tzinfo=AZT),
    )
    admin_container.fine_service.mark_paid(admin, vid)
    assert admin_container.violation_repository.get_by_id(vid).status == "PAID"
