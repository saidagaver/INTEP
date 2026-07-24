"""app/services/report_service.py — report
export, protected by the `CAN_EXPORT_REPORT` permission. Every export
is logged as `AuditLogType.EXPORT`."""
import csv
import io
from typing import Optional

from ..security.rbac import require_permission
from .audit_service import AuditLogType, AuditService
from .authorization_service import AuthorizationService


class ReportService:
    def __init__(self, violation_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.violation_repository = violation_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_EXPORT_REPORT")
    def export_violations_csv(self, actor_username: str, plate: Optional[str] = None) -> str:
        """Returns the CSV text (as a string) — writing it to a file or
        sending it as an HTTP response is the caller's responsibility."""
        violations = (self.violation_repository.list_by_plate(plate) if plate
                      else self.violation_repository.list_all())

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id", "plate", "violation_type", "measured_speed", "limit_used",
                          "law_code", "fine_amount", "penalty_points", "status", "occurred_at"])
        for v in violations:
            writer.writerow([v.id, v.plate, v.violation_type, v.measured_speed, v.limit_used,
                              v.law_code, v.fine_amount, v.penalty_points, v.status, v.occurred_at])

        self.audit_service.log(actor_username, f"{AuditLogType.EXPORT}.violations_csv",
                                f"plate_filter={plate} count={len(violations)}")
        return buffer.getvalue()
