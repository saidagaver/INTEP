"""tests/integration/services/test_rbac_gaps_phase1.py — Phase 1 audit tapıntısı:
`VehicleService` PII oxu metodları, `RetentionService` təmizləmə
tetikləyiciləri VƏ `SecurityMonitoringService.get_dashboard()` ƏVVƏLLƏR HEÇ
BİR RBAC yoxlaması olmadan çağırıla bilirdi. `test_authorization_coverage.py`
bunu tutmurdu, çünki `get_`/`list_` ilə başlayan metodları QƏSDƏN "read-only,
privilege-mutasiya etmir" fərziyyəsi ilə skan xaricində saxlayır — bu
fərziyyə PII OXUNMASI kimi HƏSSAS-AMMA-QEYRİ-MUTASİYA EDİCİ metodlar üçün
düz DEYİL. Bu test faylı o boşluğu davranış səviyyəsində bağlayır."""
import pytest

from radar_sistemi.app.exceptions import PermissionDeniedException
from radar_sistemi.app.schemas.dto import VehicleRegistrationDTO


def test_vehicle_pii_reads_require_can_manage_vehicles(admin_container):
    c = admin_container
    vehicle_id = c.vehicle_service.register("test.superadmin", VehicleRegistrationDTO(
        vin="VF1AAAAA000123456", current_plate="77 XY 777",
    ))
    c.vehicle_service.register_owner("test.superadmin", vehicle_id, "Test Owner")

    c.authentication_service.create_admin("test.superadmin", "no.perms", "Str0ng!Passw0rd#2026", role="ReadOnly")

    with pytest.raises(PermissionDeniedException):
        c.vehicle_service.get_by_vin("no.perms", "VF1AAAAA000123456")
    with pytest.raises(PermissionDeniedException):
        c.vehicle_service.get_by_plate("no.perms", "77 XY 777")
    with pytest.raises(PermissionDeniedException):
        c.vehicle_service.get_current_owner("no.perms", vehicle_id)
    with pytest.raises(PermissionDeniedException):
        c.vehicle_service.get_ownership_history("no.perms", vehicle_id)

    # SuperAdmin (CAN_MANAGE_VEHICLES daxil, bax _SEED_ROLE_PERMISSIONS) uğurla oxuya bilir.
    assert c.vehicle_service.get_by_vin("test.superadmin", "VF1AAAAA000123456") is not None
    assert c.vehicle_service.get_current_owner("test.superadmin", vehicle_id).owner_name == "Test Owner"


def test_retention_triggers_require_can_manage_retention(admin_container):
    c = admin_container
    c.authentication_service.create_admin("test.superadmin", "no.perms", "Str0ng!Passw0rd#2026", role="ReadOnly")

    with pytest.raises(PermissionDeniedException):
        c.retention_service.trigger_purge_as("no.perms")
    with pytest.raises(PermissionDeniedException):
        c.retention_service.trigger_cleanup_as("no.perms")

    # SuperAdmin uğurla tetikləyə bilir; nəticə növ etibarilə düzgündür.
    result = c.retention_service.trigger_purge_as("test.superadmin")
    assert isinstance(result, dict) and "violations" in result


def test_security_dashboard_requires_can_view_security_dashboard(admin_container):
    c = admin_container
    c.authentication_service.create_admin("test.superadmin", "no.perms", "Str0ng!Passw0rd#2026", role="ReadOnly")

    with pytest.raises(PermissionDeniedException):
        c.security_monitoring_service.get_dashboard("no.perms")

    dashboard = c.security_monitoring_service.get_dashboard("test.superadmin")
    assert dashboard.disk_used_percent >= 0.0
