"""app/services/whitelist_service.py — v5: Whitelist management (protected by RBAC)."""
from ..security.rbac import require_permission
from ..validators.plate import normalize_plate
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class WhitelistService:
    def __init__(self, whitelist_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.whitelist_repository = whitelist_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_MANAGE_WHITELIST")
    def add(self, actor_username: str, plate: str, reason: str = "") -> None:
        plate = normalize_plate(plate)
        self.whitelist_repository.add(plate, reason)
        self.audit_service.log(actor_username, "add_whitelist_plate", f"{plate}: {reason}")

    @require_permission("CAN_MANAGE_WHITELIST")
    def remove(self, actor_username: str, plate: str) -> None:
        plate = normalize_plate(plate)
        self.whitelist_repository.remove(plate)
        self.audit_service.log(actor_username, "remove_whitelist_plate", plate)

    def is_whitelisted(self, plate: str) -> bool:
        return self.whitelist_repository.is_whitelisted(normalize_plate(plate))
