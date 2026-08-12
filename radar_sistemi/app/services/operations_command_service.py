"""
app/services/operations_command_service.py — v5.2 (VOLUME IV §51): National
Operations Command & Control Platform — Incident Lifecycle, Alert
Correlation, Shift Management, Operational Command (maker-checker).
"""
from datetime import timedelta
from typing import Optional

from ..exceptions import AppException
from ..security.rbac import require_permission
from ..utils.datetime_utils import now_azt
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class SelfApprovalNotAllowedException(AppException):
    default_error_code = "SELF_APPROVAL_NOT_ALLOWED"
    default_http_status = 409

    def __init__(self):
        super().__init__("The user who requested the command cannot approve it (Separation of Duties)")


class OperationsCommandService:
    def __init__(self, operations_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.operations_repository = operations_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    # --- Incident Lifecycle: DETECTED -> CLASSIFIED -> ASSIGNED -> RESPONDING -> RESOLVED -> REVIEWED ---
    def report_incident(self, title: str, category: str, priority: str,
                        source_component: Optional[str] = None) -> int:
        incident_id = self.operations_repository.create_incident(title, category, priority, source_component)
        self.audit_service.log("system", "incident_detected", f"id={incident_id} {title} ({priority})")
        return incident_id

    @require_permission("CAN_MANAGE_INCIDENTS")
    def classify(self, actor_username: str, incident_id: int, category: str, priority: str) -> None:
        self.operations_repository.classify(incident_id, category, priority)
        self.audit_service.log(actor_username, "incident_classified", f"id={incident_id} -> {priority}/{category}")

    @require_permission("CAN_MANAGE_INCIDENTS")
    def assign(self, actor_username: str, incident_id: int, assigned_to: str) -> None:
        self.operations_repository.assign(incident_id, assigned_to)
        self.audit_service.log(actor_username, "incident_assigned", f"id={incident_id} -> {assigned_to}")

    @require_permission("CAN_MANAGE_INCIDENTS")
    def start_response(self, actor_username: str, incident_id: int) -> None:
        self.operations_repository.start_response(incident_id)
        self.audit_service.log(actor_username, "incident_response_started", f"id={incident_id}")

    @require_permission("CAN_MANAGE_INCIDENTS")
    def resolve(self, actor_username: str, incident_id: int, root_cause: str) -> None:
        self.operations_repository.resolve(incident_id, root_cause)
        self.audit_service.log(actor_username, "incident_resolved", f"id={incident_id}: {root_cause}")

    @require_permission("CAN_MANAGE_INCIDENTS")
    def review(self, actor_username: str, incident_id: int) -> None:
        self.operations_repository.review(incident_id)
        self.audit_service.log(actor_username, "incident_reviewed", f"id={incident_id}")

    def list_open_incidents(self):
        return self.operations_repository.list_open()

    # --- Alert Correlation ---
    def correlate_recent_incidents(self, source_component: str, window_minutes: int = 15) -> Optional[int]:
        """If 2+ incidents from the same component have been detected
        within the last `window_minutes`, links them into ONE root-cause
        group (simple time-window correlation — a simplified analog of
        real SIEM correlation engines)."""
        since = (now_azt() - timedelta(minutes=window_minutes)).isoformat()
        recent = self.operations_repository.list_recent_by_component(source_component, since)
        if len(recent) < 2:
            return None
        group_id = self.operations_repository.create_correlation_group(
            root_cause_hint=f"{source_component} — {len(recent)} incidents within {window_minutes} min"
        )
        for incident in recent:
            self.operations_repository.link_incident_to_group(incident.id, group_id)
        self.audit_service.log("system", "alerts_correlated",
                                f"component={source_component} group_id={group_id} count={len(recent)}")
        return group_id

    def get_correlation_group(self, group_id: int):
        return self.operations_repository.get_group_incidents(group_id)

    # --- Shift Management ---
    def start_shift(self, username: str, region: Optional[str] = None,
                    responsibility_area: Optional[str] = None) -> int:
        shift_id = self.operations_repository.start_shift(username, region, responsibility_area)
        self.audit_service.log(username, "shift_started", f"region={region}")
        return shift_id

    def end_shift(self, username: str, shift_id: int) -> None:
        self.operations_repository.end_shift(shift_id)
        self.audit_service.log(username, "shift_ended", f"shift_id={shift_id}")

    def is_on_shift(self, username: str) -> bool:
        return self.operations_repository.get_active_shift(username) is not None

    # --- Operational Command (maker-checker) ---
    @require_permission("CAN_EXECUTE_OPERATIONAL_COMMAND")
    def request_command(self, actor_username: str, command_type: str, target: str) -> int:
        command_id = self.operations_repository.request_command(command_type, target, actor_username)
        self.audit_service.log(actor_username, "operational_command_requested",
                                f"id={command_id} {command_type} -> {target}")
        return command_id

    @require_permission("CAN_APPROVE_OPERATIONAL_COMMAND")
    def approve_command(self, actor_username: str, command_id: int) -> None:
        command = self.operations_repository.get_command(command_id)
        if command.requested_by == actor_username:
            raise SelfApprovalNotAllowedException()
        self.operations_repository.approve_command(command_id, actor_username)
        self.audit_service.log(actor_username, "operational_command_approved", f"id={command_id}")

    @require_permission("CAN_APPROVE_OPERATIONAL_COMMAND")
    def reject_command(self, actor_username: str, command_id: int, reason: str) -> None:
        self.operations_repository.reject_command(command_id)
        self.audit_service.log(actor_username, "operational_command_rejected", f"id={command_id}: {reason}")

    @require_permission("CAN_EXECUTE_OPERATIONAL_COMMAND")
    def execute_command(self, actor_username: str, command_id: int, executor_fn=None) -> str:
        command = self.operations_repository.get_command(command_id)
        if command.status != "APPROVED":
            raise AppException(f"Command must be in 'APPROVED' status (currently: {command.status})",
                                error_code="COMMAND_NOT_APPROVED")
        try:
            result = executor_fn(command) if executor_fn else "OK (simulated)"
            self.operations_repository.record_execution(command_id, str(result), success=True)
            self.audit_service.log(actor_username, "operational_command_executed", f"id={command_id}: {result}")
            return result
        except Exception as exc:
            self.operations_repository.record_execution(command_id, str(exc), success=False)
            self.audit_service.log(actor_username, "operational_command_failed", f"id={command_id}: {exc}",
                                    success=False)
            raise
