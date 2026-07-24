"""
app/services/iag_service.py — v5.2 (VOLUME IV §21): Identity & Access
Governance — JIT Access, Break-Glass, Access Certification, PAM Session.
"""

from ..security.rbac import require_permission
from .audit_service import AuditLogType, AuditService
from .authorization_service import AuthorizationService


class IAGService:
    def __init__(self, iag_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.iag_repository = iag_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    # --- JIT (Just-In-Time) Access ---
    @require_permission("CAN_GRANT_JIT_ACCESS")
    def grant_jit_access(self, actor_username: str, target_username: str, permission_name: str,
                          justification: str, ttl_minutes: int = 60) -> int:
        grant_id = self.iag_repository.grant_jit_access(
            target_username, permission_name, justification, actor_username, ttl_minutes,
        )
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.jit_access_granted",
                                f"target={target_username} permission={permission_name} "
                                f"ttl={ttl_minutes}dəq: {justification}")
        return grant_id

    def has_effective_permission(self, username: str, permission_name: str) -> bool:
        """Returns `True` if there is an ACTIVE JIT grant, even if it is
        NOT present in RBAC. Integration into service methods could be
        coordinated via an extension of `AuthorizationService.
        has_permission()` (future work) — for now this is an INDEPENDENT
        check point."""
        if self.authorization_service.has_permission(username, permission_name):
            return True
        return self.iag_repository.has_active_jit_grant(username, permission_name)

    @require_permission("CAN_GRANT_JIT_ACCESS")
    def revoke_jit_grant(self, actor_username: str, grant_id: int) -> None:
        self.iag_repository.revoke_jit_grant(grant_id)
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.jit_access_revoked",
                                f"grant_id={grant_id}")

    # --- Break-Glass Emergency Access ---
    @require_permission("CAN_USE_BREAK_GLASS")
    def activate_break_glass(self, actor_username: str, reason: str, ttl_minutes: int = 30) -> int:
        log_id = self.iag_repository.activate_break_glass(actor_username, reason, ttl_minutes)
        # Break-Glass is ALWAYS logged IMMEDIATELY at SECURITY level —
        # NO delay/concealment (§11 requirement).
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.break_glass_activated",
                                f"reason={reason} ttl={ttl_minutes}dəq", success=True)
        return log_id

    def is_break_glass_active(self, username: str) -> bool:
        return self.iag_repository.is_break_glass_active(username)

    @require_permission("CAN_USE_BREAK_GLASS")
    def deactivate_break_glass(self, actor_username: str, log_id: int) -> None:
        self.iag_repository.deactivate_break_glass(log_id)
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.break_glass_deactivated",
                                f"log_id={log_id}")

    @require_permission("CAN_REVIEW_BREAK_GLASS")
    def review_break_glass_usage(self, actor_username: str, log_id: int, notes: str) -> None:
        """§11: EVERY use of Break-Glass must SUBSEQUENTLY be reviewed by
        an INDEPENDENT person (Security Administrator)."""
        self.iag_repository.record_break_glass_review(log_id, actor_username, notes)
        self.audit_service.log(actor_username, "break_glass_reviewed", f"log_id={log_id}: {notes}")

    def list_unreviewed_break_glass(self):
        return self.iag_repository.list_unreviewed_break_glass()

    # --- Access Certification ---
    @require_permission("CAN_MANAGE_ACCESS_CERTIFICATION")
    def start_certification_campaign(self, actor_username: str, title: str) -> int:
        campaign_id = self.iag_repository.start_campaign(title, actor_username)
        self.audit_service.log(actor_username, "access_certification_started", title)
        return campaign_id

    @require_permission("CAN_MANAGE_ACCESS_CERTIFICATION")
    def add_certification_item(self, actor_username: str, campaign_id: int, username: str,
                                role_name: str) -> int:
        return self.iag_repository.add_certification_item(campaign_id, username, role_name)

    @require_permission("CAN_MANAGE_ACCESS_CERTIFICATION")
    def decide_certification_item(self, actor_username: str, item_id: int, decision: str) -> None:
        if decision not in ("CERTIFIED", "REVOKED"):
            raise ValueError("decision 'CERTIFIED' və ya 'REVOKED' olmalıdır")
        self.iag_repository.decide_certification_item(item_id, decision, actor_username)
        self.audit_service.log(actor_username, "access_certification_decision",
                                f"item_id={item_id}: {decision}")

    @require_permission("CAN_MANAGE_ACCESS_CERTIFICATION")
    def close_campaign(self, actor_username: str, campaign_id: int) -> None:
        self.iag_repository.close_campaign(campaign_id)
        self.audit_service.log(actor_username, "access_certification_closed", f"campaign_id={campaign_id}")

    def list_campaign_items(self, campaign_id: int):
        return self.iag_repository.list_campaign_items(campaign_id)

    # --- PAM Session ---
    def start_pam_session(self, username: str, reason: str) -> int:
        session_id = self.iag_repository.start_pam_session(username, reason)
        self.audit_service.log(username, f"{AuditLogType.SECURITY}.pam_session_started", reason)
        return session_id

    def log_pam_command(self, session_id: int, command: str) -> None:
        self.iag_repository.log_pam_command(session_id, command)

    def end_pam_session(self, username: str, session_id: int) -> None:
        self.iag_repository.end_pam_session(session_id)
        self.audit_service.log(username, f"{AuditLogType.SECURITY}.pam_session_ended", f"session_id={session_id}")
