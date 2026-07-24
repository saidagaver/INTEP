"""tests/integration/national_platform/test_ai_model_lifecycle.py — AI Model
Registry lifecycle + Separation of Duties (maker-checker)."""
import pytest

from radar_sistemi.app.exceptions import PermissionDeniedException
from radar_sistemi.app.services.ai_model_service import SelfApprovalNotAllowedException


def test_full_lifecycle_with_different_actors(admin_container):
    admin_container.authentication_service.create_admin("test.superadmin", "ai1", "Str0ng!Passw0rd#2026", role="AI Administrator")
    model_id = admin_container.ai_model_service.register("ai1", "SeatbeltNet", "1.0", "SEATBELT")
    assert admin_container.ai_model_repository.get_by_id(model_id).status == "REGISTERED"

    admin_container.ai_model_service.mark_tested("ai1", model_id)
    admin_container.ai_model_service.mark_evaluated("ai1", model_id)
    assert admin_container.ai_model_repository.get_by_id(model_id).status == "EVALUATED"

    admin_container.ai_model_service.approve("test.superadmin", model_id)
    assert admin_container.ai_model_repository.get_by_id(model_id).status == "APPROVED"

    admin_container.ai_model_service.deploy_to_production("test.superadmin", model_id)
    model = admin_container.ai_model_repository.get_by_id(model_id)
    assert model.status == "PRODUCTION"
    assert model.deployed_at is not None

    admin_container.ai_model_service.retire("ai1", model_id, "yeni versiya ilə əvəz edildi")
    assert admin_container.ai_model_repository.get_by_id(model_id).status == "RETIRED"


def test_self_approval_blocked(admin_container):
    model_id = admin_container.ai_model_service.register("test.superadmin", "PhoneNet", "1.0", "PHONE_USE")
    with pytest.raises(SelfApprovalNotAllowedException):
        admin_container.ai_model_service.approve("test.superadmin", model_id)


def test_registration_requires_permission(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "ro1", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.ai_model_service.register("ro1", "X", "1.0", "SEATBELT")


def test_get_production_model_for_category(admin_container):
    admin_container.authentication_service.create_admin("test.superadmin", "ai1", "Str0ng!Passw0rd#2026", role="AI Administrator")
    model_id = admin_container.ai_model_service.register("ai1", "ANPR-Model", "2.0", "ANPR")
    admin_container.ai_model_service.approve("test.superadmin", model_id)
    admin_container.ai_model_service.deploy_to_production("test.superadmin", model_id)
    prod = admin_container.ai_model_service.get_production_model("ANPR")
    assert prod is not None
    assert prod.name == "ANPR-Model"
