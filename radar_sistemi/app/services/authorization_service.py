"""
app/services/authorization_service.py — Authorization (RBAC + permission
engine).

- **Role catalog**: SuperAdmin, SystemAdmin, "Traffic Authority Operator",
  Auditor, Support, ReadOnly, "Monitoring Operator", plus `Operator`/
  `Police` (kept for backward compatibility with earlier role names).
- **Permissions**: CAN_CREATE_RADAR, CAN_DELETE_RADAR, CAN_EDIT_ROAD,
  CAN_EXPORT_REPORT, CAN_APPROVE_APPEAL, CAN_VIEW_EVIDENCE,
  CAN_MANAGE_ROLES, and the national-platform/CV/AI/IAG permission set
  below.
- **Dynamic permissions**: `create_permission()`/`grant_permission()` let
  a new permission be created and attached to a role at RUNTIME, without
  a code change (requires `CAN_MANAGE_ROLES`).
- **Security logging**: `check_permission()` records a denied attempt as
  a `SECURITY.permission_denied` audit entry when an `audit_service` is
  configured.
"""
from typing import List, Optional

from ..exceptions import PermissionDeniedException
from ..repositories.role_repository import RoleRepository
from .audit_service import AuditLogType, AuditService

# Full role catalog, including roles kept for backward compatibility
# (`Operator`/`Police`) with earlier deployments.
_SEED_ROLES = [
    ("SuperAdmin", "Full authority — access to all functions"),
    ("SystemAdmin", "System configuration, user/role management"),
    ("Traffic Authority Operator", "Day-to-day operations (radar/road setup, whitelist, VIN registry)"),
    ("Auditor", "Read-only audit/report access"),
    ("Support", "Technical support — radar health/configuration"),
    ("ReadOnly", "Read-only access"),
    ("Monitoring Operator", "Real-time monitoring (radar health, security indicators)"),
    ("Operator", "(legacy role, equivalent authority to 'Traffic Authority Operator') — backward compatibility"),
    ("Police", "Violation review / appeal investigation"),
    # --- National platform roles ---
    ("AI Administrator", "AI model registration/lifecycle management (no approval authority — separation of duties)"),
    ("Security Administrator", "Break-glass activation / JIT access grants / security administration"),
    ("Supervisor", "Supervisor-level approval of CV human-review decisions (four-eyes)"),
]

# Full permission catalog.
_SEED_PERMISSIONS = [
    ("CAN_EDIT_LAW", "Amend a law article"),
    ("CAN_DELETE_VIOLATION", "Void a violation"),
    ("CAN_VIEW_AUDIT", "View the audit log"),
    ("CAN_MANAGE_WHITELIST", "Add/remove whitelist entries"),
    ("CAN_MANAGE_RADAR", "General management of radar/road infrastructure"),
    ("CAN_CREATE_RADAR", "Register a new radar device"),
    ("CAN_DELETE_RADAR", "Deactivate/decommission a radar device"),
    ("CAN_EDIT_ROAD", "Modify road/segment/closure data"),
    ("CAN_EDIT_SPEED_LIMIT", "Modify a radar's speed limit"),
    ("CAN_REVIEW_VIOLATION", "Review a violation (appeal intake)"),
    ("CAN_APPROVE_APPEAL", "Issue a FINAL decision on an appeal"),
    ("CAN_MANAGE_USERS", "Admin account / role / session management"),
    ("CAN_MANAGE_ROLES", "Create a new role/permission (dynamic permission)"),
    ("CAN_MANAGE_VEHICLES", "Manage the Vehicle/VehicleOwner registry"),
    ("CAN_MANAGE_SETTINGS", "Modify SystemSettings values"),
    ("CAN_EXPORT_REPORT", "Export a report/data set (CSV, etc.)"),
    ("CAN_VIEW_EVIDENCE", "View the evidence chain and custody history"),
    ("CAN_MARK_VIOLATION_PAID", "Mark a violation as PAID — part of the same violation-lifecycle "
                                 "permission family as review/appeal/void, held by the Police role"),
    # --- National platform (CV/AI/IAG/governance/operations command) ---
    ("CAN_MANAGE_CAMERA", "Manage camera registration/status"),
    ("CAN_REVIEW_CV_EVENT", "Review a CV detection event as an operator (human review)"),
    ("CAN_APPROVE_CV_EVENT", "Approve an operator's decision as a supervisor (four-eyes)"),
    ("CAN_MANAGE_AI_MODELS", "Register an AI model"),
    ("CAN_APPROVE_AI_MODEL", "Approve an AI model for production (registrant != approver)"),
    ("CAN_MANAGE_DEVICE_IDENTITY", "Manage device certificates (radar/camera)"),
    ("CAN_MANAGE_API_CLIENTS", "Register external API clients"),
    ("CAN_GRANT_JIT_ACCESS", "Grant just-in-time (JIT) access"),
    ("CAN_USE_BREAK_GLASS", "Activate emergency (break-glass) access"),
    ("CAN_REVIEW_BREAK_GLASS", "Perform post-hoc review of break-glass usage"),
    ("CAN_MANAGE_ACCESS_CERTIFICATION", "Run an access certification campaign"),
    ("CAN_MANAGE_DATA_GOVERNANCE", "Manage the data catalog / data quality / key rotation registry"),
    ("CAN_MANAGE_INCIDENTS", "Create/assign an incident"),
    ("CAN_APPROVE_OPERATIONAL_COMMAND", "Approve an operational command (maker-checker)"),
    ("CAN_EXECUTE_OPERATIONAL_COMMAND", "Execute an operational command"),
    # --- Closed RBAC gaps (Phase 1 audit findings) ---
    ("CAN_VIEW_SECURITY_DASHBOARD", "View the security monitoring dashboard "
                                     "(locked accounts / failed-login IPs / radar health)"),
    ("CAN_MANAGE_RETENTION", "Manually trigger the retention policy (purge of old records)"),
]

_SEED_ROLE_PERMISSIONS = {
    "SuperAdmin": [p for p, _ in _SEED_PERMISSIONS],
    "SystemAdmin": ["CAN_MANAGE_USERS", "CAN_MANAGE_ROLES", "CAN_MANAGE_SETTINGS", "CAN_VIEW_AUDIT",
                    "CAN_VIEW_SECURITY_DASHBOARD", "CAN_MANAGE_RETENTION"],
    "Traffic Authority Operator": ["CAN_MANAGE_RADAR", "CAN_CREATE_RADAR", "CAN_MANAGE_WHITELIST",
                                    "CAN_EDIT_SPEED_LIMIT", "CAN_MANAGE_VEHICLES", "CAN_EDIT_ROAD",
                                    "CAN_REVIEW_CV_EVENT"],
    "Auditor": ["CAN_VIEW_AUDIT", "CAN_VIEW_EVIDENCE", "CAN_EXPORT_REPORT", "CAN_VIEW_SECURITY_DASHBOARD"],
    "Support": ["CAN_MANAGE_RADAR"],
    "ReadOnly": [],
    "Monitoring Operator": ["CAN_VIEW_AUDIT", "CAN_MANAGE_INCIDENTS", "CAN_EXECUTE_OPERATIONAL_COMMAND",
                             "CAN_VIEW_SECURITY_DASHBOARD"],
    "Operator": ["CAN_MANAGE_RADAR", "CAN_MANAGE_WHITELIST", "CAN_EDIT_SPEED_LIMIT", "CAN_MANAGE_VEHICLES",
                 "CAN_REVIEW_CV_EVENT"],
    "Police": ["CAN_REVIEW_VIOLATION", "CAN_APPROVE_APPEAL", "CAN_VIEW_AUDIT", "CAN_DELETE_VIOLATION",
               "CAN_VIEW_EVIDENCE", "CAN_MARK_VIOLATION_PAID"],
    "AI Administrator": ["CAN_MANAGE_AI_MODELS", "CAN_MANAGE_CAMERA"],
    "Security Administrator": ["CAN_GRANT_JIT_ACCESS", "CAN_USE_BREAK_GLASS", "CAN_REVIEW_BREAK_GLASS",
                                "CAN_MANAGE_ACCESS_CERTIFICATION", "CAN_MANAGE_DEVICE_IDENTITY",
                                "CAN_MANAGE_API_CLIENTS", "CAN_MANAGE_DATA_GOVERNANCE",
                                "CAN_VIEW_SECURITY_DASHBOARD"],
    "Supervisor": ["CAN_APPROVE_CV_EVENT", "CAN_APPROVE_OPERATIONAL_COMMAND", "CAN_MANAGE_INCIDENTS"],
}


class AuthorizationService:
    def __init__(self, role_repository: RoleRepository, audit_service: Optional[AuditService] = None):
        self.role_repository = role_repository
        self.audit_service = audit_service

    def seed_defaults(self) -> None:
        for role_name, desc in _SEED_ROLES:
            self.role_repository.seed_role(role_name, desc)
        for perm_name, desc in _SEED_PERMISSIONS:
            self.role_repository.seed_permission(perm_name, desc)
        for role_name, perms in _SEED_ROLE_PERMISSIONS.items():
            for perm_name in perms:
                self.role_repository.grant(role_name, perm_name)

    def assign_role(self, actor_username: str, username: str, role_name: str) -> None:
        """Requires CAN_MANAGE_USERS — "admin account / role / session
        management" already covers this exact operation in the permission
        catalog (see `_SEED_PERMISSIONS`). `AuthorizationService` does not
        hold a reference to itself, so the `@require_permission` decorator
        cannot be used HERE — it is checked manually, the same pattern used
        by `create_permission`/`grant_permission`."""
        self.check_permission(actor_username, "CAN_MANAGE_USERS")
        self.role_repository.assign_role_to_user(username, role_name)
        if self.audit_service:
            self.audit_service.log(actor_username, "assign_role", f"{username} <- {role_name}")

    def get_roles(self, username: str) -> List[str]:
        return self.role_repository.get_roles_for_user(username)

    def has_permission(self, username: str, permission_name: str) -> bool:
        return self.role_repository.has_permission(username, permission_name)

    def check_permission(self, username: str, permission_name: str) -> None:
        """Raises `PermissionDeniedException` if the permission is missing,
        and (when an `audit_service` is configured) records a
        `SECURITY.permission_denied` audit entry — see the
        `security/rbac.py: require_permission()` decorator."""
        if not self.has_permission(username, permission_name):
            if self.audit_service:
                self.audit_service.log(
                    username, f"{AuditLogType.SECURITY}.permission_denied",
                    f"required permission: {permission_name}", success=False,
                )
            raise PermissionDeniedException(username, permission_name)

    # --- Dynamic permissions ---
    def create_permission(self, actor_username: str, permission_name: str, description: str) -> None:
        self.check_permission(actor_username, "CAN_MANAGE_ROLES")
        self.role_repository.seed_permission(permission_name, description)
        if self.audit_service:
            self.audit_service.log(actor_username, "create_permission", permission_name)

    def grant_permission(self, actor_username: str, role_name: str, permission_name: str) -> None:
        self.check_permission(actor_username, "CAN_MANAGE_ROLES")
        self.role_repository.grant(role_name, permission_name)
        if self.audit_service:
            self.audit_service.log(actor_username, "grant_permission", f"{role_name} <- {permission_name}")

    def list_permissions_for_role(self, role_name: str) -> List[str]:
        return self.role_repository.list_permissions_for_role(role_name)
