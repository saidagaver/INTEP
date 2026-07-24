"""tests/integration/national_platform/test_device_identity.py — DeviceCertificate + APIClient."""
def test_certificate_issue_trust_revoke_cycle(admin_container):
    serial = admin_container.device_identity_service.issue_certificate("test.superadmin", "RADAR", "RADAR-01")
    assert admin_container.device_identity_service.is_device_trusted("RADAR", "RADAR-01") is True

    admin_container.device_identity_service.revoke_certificate("test.superadmin", serial, "compromised")
    assert admin_container.device_identity_service.is_device_trusted("RADAR", "RADAR-01") is False


def test_untrusted_by_default(admin_container):
    assert admin_container.device_identity_service.is_device_trusted("CAMERA", "CAM-NEVER-ISSUED") is False


def test_api_client_registration_returns_secret_once_and_stores_only_hash(admin_container):
    client_id, secret = admin_container.device_identity_service.register_api_client(
        "test.superadmin", "PartnerSystem", ["read:violations"]
    )
    row = admin_container.db.execute("SELECT secret_hash FROM APIClient WHERE client_id = ?", (client_id,)).fetchone()
    assert secret not in row["secret_hash"]  # xam sirr bazada saxlanılmır


def test_expiring_certificates_listed(admin_container):
    admin_container.device_identity_repository.issue_certificate("RADAR", "RADAR-EXP", "SN-EXP", "fp", validity_days=1)
    expiring = admin_container.device_identity_service.list_expiring_certificates(within_days=30)
    assert any(row["device_code"] == "RADAR-EXP" for row in expiring)
