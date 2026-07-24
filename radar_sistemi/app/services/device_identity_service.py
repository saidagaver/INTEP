"""
app/services/device_identity_service.py — v5.2 (VOLUME I §6.7, VOLUME II
§10-11): Device Identity (radar/camera certificates) + API Client
management.

NOTE (honesty): a real X.509 certificate chain/PKI infrastructure
(HSM-stored root key) is out of scope for this prototype — this only
models management of certificate METADATA (serial number, key
fingerprint, validity period, revocation status). In a real deployment,
the serial number/fingerprint should come from an ACTUAL PKI (e.g. an
internal CA).
"""
import secrets
from typing import List

from ..security.hashing import hash_password, new_salt
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class DeviceIdentityService:
    def __init__(self, device_identity_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.device_identity_repository = device_identity_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_MANAGE_DEVICE_IDENTITY")
    def issue_certificate(self, actor_username: str, device_type: str, device_code: str,
                          validity_days: int = 365) -> str:
        serial = f"CERT-{secrets.token_hex(8).upper()}"
        fingerprint = secrets.token_hex(32)
        self.device_identity_repository.issue_certificate(
            device_type, device_code, serial, fingerprint, validity_days,
        )
        self.audit_service.log(actor_username, "device_certificate_issued",
                                f"{device_type}:{device_code} serial={serial}")
        return serial

    @require_permission("CAN_MANAGE_DEVICE_IDENTITY")
    def revoke_certificate(self, actor_username: str, certificate_serial: str, reason: str) -> None:
        self.device_identity_repository.revoke_certificate(certificate_serial, reason)
        self.audit_service.log(actor_username, "device_certificate_revoked",
                                f"serial={certificate_serial}: {reason}")

    def is_device_trusted(self, device_type: str, device_code: str) -> bool:
        cert = self.device_identity_repository.get_active_certificate(device_type, device_code)
        if cert is None:
            return False
        from ..utils.datetime_utils import now_azt
        return cert["expires_at"] > now_azt().isoformat()

    def list_expiring_certificates(self, within_days: int = 30) -> List[tuple]:
        return self.device_identity_repository.list_expiring_soon(within_days)

    # --- API Client Management ---
    @require_permission("CAN_MANAGE_API_CLIENTS")
    def register_api_client(self, actor_username: str, client_name: str, scopes: List[str],
                            rate_limit_per_minute: int = 60) -> tuple:
        """Returns: (client_id, client_secret) — the SECRET is returned
        ONLY ONCE; ONLY its hash is stored in the database."""
        client_id = f"client_{secrets.token_hex(6)}"
        client_secret = secrets.token_urlsafe(32)
        salt = new_salt()
        secret_hash = hash_password(client_secret, salt).hex() + ":" + salt.hex()
        self.device_identity_repository.register_client(
            client_id, client_name, secret_hash, scopes, actor_username, rate_limit_per_minute,
        )
        self.audit_service.log(actor_username, "api_client_registered", f"{client_id}: {client_name}")
        return client_id, client_secret

    @require_permission("CAN_MANAGE_API_CLIENTS")
    def deactivate_api_client(self, actor_username: str, client_id: str) -> None:
        self.device_identity_repository.deactivate_client(client_id)
        self.audit_service.log(actor_username, "api_client_deactivated", client_id)
