"""tests/integration/services/test_authorization_service.py — RBAC/Permission Engine (§6)."""
import pytest

from radar_sistemi.app.exceptions import PermissionDeniedException


def test_seed_defaults_creates_expected_roles(container):
    container.authorization_service.seed_defaults()
    roles = [r[0] for r in container.role_repository.db.execute("SELECT role_name FROM Role").fetchall()]
    assert "SuperAdmin" in roles and "ReadOnly" in roles


def test_superadmin_has_all_seeded_permissions(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "admin1", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    assert container.authorization_service.has_permission("admin1", "CAN_EDIT_LAW")
    assert container.authorization_service.has_permission("admin1", "CAN_EDIT_SPEED_LIMIT")


def test_readonly_has_no_permissions(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "ro1", "Str0ng!Passw0rd#2026", role="ReadOnly")
    assert not container.authorization_service.has_permission("ro1", "CAN_EDIT_LAW")


def test_check_permission_raises_when_missing(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "ro1", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authorization_service.check_permission("ro1", "CAN_EDIT_LAW")


def test_assign_role_rejected_without_can_manage_users(container):
    """Reconciliation finding (Phase 2B): assign_role daha əvvəl HEÇ bir icazə
    yoxlaması aparmırdı — istənilən aktyor istənilən istifadəçini SuperAdmin edə
    bilərdi. İndi CAN_MANAGE_USERS tələb olunur."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "provisioner", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("provisioner", "ro1", "Str0ng!Passw0rd#2026", role="ReadOnly")
    container.authentication_service.create_admin("provisioner", "victim", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authorization_service.assign_role("ro1", "victim", "SuperAdmin")
    assert container.authorization_service.has_permission("victim", "CAN_EDIT_LAW") is False


def test_assign_role_succeeds_for_system_admin_and_is_audited(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "sysadmin1", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("sysadmin1", "newuser", "Str0ng!Passw0rd#2026", role="ReadOnly")
    container.authorization_service.assign_role("sysadmin1", "newuser", "Police")
    assert container.authorization_service.has_permission("newuser", "CAN_REVIEW_VIOLATION") is True
    audit_rows = container.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action = 'assign_role'", ("sysadmin1",)
    ).fetchall()
    assert len(audit_rows) == 1
    assert "Police" in audit_rows[0]["details"]
