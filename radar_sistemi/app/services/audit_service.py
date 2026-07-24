"""
app/services/audit_service.py — every module writes to the audit trail
through this single service.

`AuditService.log()` automatically fills ip/browser/device/session_id/
request_id from `core.context.current_context()` — the caller usually
provides only `actor`/`action`/`details`.

Log Types: the LOGIN/LOGOUT/INSERT/UPDATE/DELETE/SEARCH/EXPORT/ERROR/
SECURITY categories are used as a prefix of the `action` field (e.g.
`"LOGIN.success"`, `"DELETE.violation"`) — no separate column exists
(the `action` TEXT field is sufficient), but the `AuditLogType`
constants are provided to enforce the convention.
"""
from typing import Optional

from ..core.context import current_context
from ..core.logger import get_logger
from ..repositories.audit_repository import AuditRepository

logger = get_logger("services.audit")


class AuditLogType:
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    SEARCH = "SEARCH"
    EXPORT = "EXPORT"
    ERROR = "ERROR"
    SECURITY = "SECURITY"


class AuditService:
    def __init__(self, audit_repository: AuditRepository):
        self.audit_repository = audit_repository

    def log(self, actor: str, action: str, details: str = "", *, before_value: Optional[str] = None,
            after_value: Optional[str] = None, success: bool = True,
            duration_ms: Optional[float] = None, error_code: Optional[str] = None,
            stack_trace: Optional[str] = None) -> None:
        ctx = current_context()
        self.audit_repository.insert(
            actor, action, details,
            ip=ctx.ip, browser=ctx.browser, device=ctx.device,
            session_id=ctx.session_id, request_id=ctx.request_id,
            before_value=before_value, after_value=after_value, success=success,
            duration_ms=duration_ms, error_code=error_code, stack_trace=stack_trace,
        )
        level = logger.security if action.startswith(AuditLogType.SECURITY) else logger.audit
        level(f"actor={actor} action={action} success={success} details={details}")

    def verify_integrity(self):
        """Verifies the entire AuditLog chain — each row's `record_hash`
        is recomputed and compared against the stored value, and
        `previous_hash` must also match the preceding row's hash.
        Returns: (is_intact, id of the first broken row)."""
        from ..utils.hash_utils import sha256_hex

        rows = self.audit_repository.list_all_for_verification()
        expected_previous = None
        for row in rows:
            recomputed = sha256_hex(row["ts"], row["actor"], row["action"], row["details"],
                                     row["before_value"], row["after_value"], row["success"],
                                     expected_previous)
            if row["previous_hash"] != expected_previous or row["record_hash"] != recomputed:
                return False, row["id"]
            expected_previous = row["record_hash"]
        return True, None
