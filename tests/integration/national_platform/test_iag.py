"""tests/integration/national_platform/test_iag.py — JIT Access / Break-Glass /
Access Certification / PAM."""
import pytest

from radar_sistemi.app.exceptions import PermissionDeniedException


@pytest.fixture
def secadmin(admin_container):
    admin_container.authentication_service.create_admin("test.superadmin", "secadmin", "Str0ng!Passw0rd#2026",
                                                          role="Security Administrator")
    admin_container.authentication_service.create_admin("test.superadmin", "bob", "Str0ng!Passw0rd#2026",
                                                          role="ReadOnly")
    return admin_container


def test_jit_grant_provides_effective_permission_until_revoked(secadmin):
    assert secadmin.iag_service.has_effective_permission("bob", "CAN_EDIT_LAW") is False
    grant_id = secadmin.iag_service.grant_jit_access("secadmin", "bob", "CAN_EDIT_LAW", "təcili", ttl_minutes=30)
    assert secadmin.iag_service.has_effective_permission("bob", "CAN_EDIT_LAW") is True
    secadmin.iag_service.revoke_jit_grant("secadmin", grant_id)
    assert secadmin.iag_service.has_effective_permission("bob", "CAN_EDIT_LAW") is False


def test_jit_grant_requires_permission(secadmin):
    with pytest.raises(PermissionDeniedException):
        secadmin.iag_service.grant_jit_access("bob", "bob", "CAN_EDIT_LAW", "özünə icazə")


def test_break_glass_activation_and_mandatory_review(secadmin):
    log_id = secadmin.iag_service.activate_break_glass("secadmin", "kritik insident")
    assert secadmin.iag_service.is_break_glass_active("secadmin") is True
    assert len(secadmin.iag_service.list_unreviewed_break_glass()) == 1

    secadmin.iag_service.review_break_glass_usage("secadmin", log_id, "əsaslandırılıb")
    assert len(secadmin.iag_service.list_unreviewed_break_glass()) == 0


def test_access_certification_campaign_flow(secadmin):
    campaign_id = secadmin.iag_service.start_certification_campaign("secadmin", "Q3 Review")
    item_id = secadmin.iag_service.add_certification_item("secadmin", campaign_id, "bob", "ReadOnly")
    secadmin.iag_service.decide_certification_item("secadmin", item_id, "CERTIFIED")
    items = secadmin.iag_service.list_campaign_items(campaign_id)
    assert items[0]["decision"] == "CERTIFIED"
    secadmin.iag_service.close_campaign("secadmin", campaign_id)


def test_pam_session_records_commands(secadmin):
    session_id = secadmin.iag_service.start_pam_session("secadmin", "acil DB müdaxiləsi")
    secadmin.iag_service.log_pam_command(session_id, "SELECT * FROM Admin")
    secadmin.iag_service.end_pam_session("secadmin", session_id)
    row = secadmin.db.execute("SELECT commands_log, ended_at FROM PAMSession WHERE id = ?", (session_id,)).fetchone()
    assert "SELECT" in row["commands_log"]
    assert row["ended_at"] is not None


def test_revoke_jit_grant_rejected_without_permission(secadmin):
    """P0-4: revoke_jit_grant mütləq CAN_GRANT_JIT_ACCESS tələb etməlidir (grant
    edən ilə EYNİ icazə səviyyəsi — kim verə bilir, O da ləğv edə bilməlidir)."""
    grant_id = secadmin.iag_service.grant_jit_access("secadmin", "bob", "CAN_EDIT_LAW", "təcili", ttl_minutes=30)
    with pytest.raises(PermissionDeniedException):
        secadmin.iag_service.revoke_jit_grant("bob", grant_id)
    # icazə rədd edildikdə qrant AKTİV qalmalıdır
    assert secadmin.iag_service.has_effective_permission("bob", "CAN_EDIT_LAW") is True


def test_deactivate_break_glass_rejected_without_permission(secadmin):
    """P0-5: deactivate_break_glass mütləq CAN_USE_BREAK_GLASS tələb etməlidir —
    aktivləşdirmə ilə EYNİ icazə səviyyəsi (activate_break_glass ilə simmetrik)."""
    log_id = secadmin.iag_service.activate_break_glass("secadmin", "kritik insident")
    with pytest.raises(PermissionDeniedException):
        secadmin.iag_service.deactivate_break_glass("bob", log_id)
    assert secadmin.iag_service.is_break_glass_active("secadmin") is True


def test_deactivate_break_glass_succeeds_for_authorized_actor_and_is_audited(secadmin):
    """P0-5: CAN_USE_BREAK_GLASS icazəsinə malik aktyor (fərdi özü və ya digər
    Security Administrator) deaktiv edə bilməli, əməliyyat audit olunmalıdır."""
    log_id = secadmin.iag_service.activate_break_glass("secadmin", "kritik insident")
    secadmin.iag_service.deactivate_break_glass("secadmin", log_id)
    assert secadmin.iag_service.is_break_glass_active("secadmin") is False
    audit_rows = secadmin.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action LIKE '%break_glass_deactivated'", ("secadmin",)
    ).fetchall()
    assert len(audit_rows) == 1
