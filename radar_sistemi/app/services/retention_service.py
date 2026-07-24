"""
app/services/retention_service.py — the retention policy.

Audit records are immutable: `AuditLog` is NOT
among the tables purged by this function — the SQLite triggers in
`migrations/0003` already reject ANY `DELETE FROM AuditLog`. The audit
history is kept PERMANENTLY (or for a period consistent with legal/
regulatory requirements) in the live table; "archiving" old records must
be done ONLY via backup + cold storage (see `scripts/backup.py`), WITHOUT
deleting from the LIVE table.
"""
from datetime import timedelta
from typing import Dict, Optional

from ..config import get_settings
from ..security.rbac import require_permission
from ..utils.datetime_utils import now_azt
from .audit_service import AuditService


class RetentionService:
    def __init__(self, violation_repository, vehicle_pass_repository, audit_repository,
                 admin_repository, audit_service: AuditService,
                 authorization_service: Optional[object] = None):
        self.violation_repository = violation_repository
        self.vehicle_pass_repository = vehicle_pass_repository
        self.audit_repository = audit_repository
        self.admin_repository = admin_repository
        self.audit_service = audit_service
        self.authorization_service = authorization_service

    def purge_expired_records(self) -> Dict[str, int]:
        settings = get_settings()
        now = now_azt()

        record_threshold = (now - timedelta(days=settings.record_retention_days)).isoformat()
        counts = {
            "violations": self.violation_repository.purge_before(record_threshold),
            "vehicle_passes": self.vehicle_pass_repository.purge_passes_before(record_threshold),
            "avg_speed_calcs": self.vehicle_pass_repository.purge_avg_speed_before(record_threshold),
        }

        # NOTE: AuditLog is NOT HERE — see the module-level comment.

        login_threshold = (now - timedelta(days=settings.login_history_retention_days)).isoformat()
        counts["login_history"] = self.admin_repository.purge_login_history_before(login_threshold)

        self.audit_service.log("system", "purge_expired_records", str(counts))
        return counts

    def cleanup_stale_pending_crossings(self) -> int:
        settings = get_settings()
        threshold = (now_azt() - timedelta(minutes=settings.stale_cache_minutes)).isoformat()
        return self.vehicle_pass_repository.delete_stale_pending(threshold)

    # --- Human-TRIGGERED entry points, protected by RBAC ---
    #
    # `purge_expired_records`/`cleanup_stale_pending_crossings`
    # (above) perform irreversible bulk DELETE operations with NO actor/
    # permission check at all. This is the SAME pattern as in
    # `EvidenceService` (see `evidence_service.py`: an unprotected "core"
    # method + an `_as`-suffixed, RBAC-protected human-facing wrapper): the
    # methods above are intended ONLY for trusted, IN-SYSTEM callers
    # (`workers/cleanup_worker.py`, migration/CLI scripts) — use these
    # wrappers INSTEAD of wiring them DIRECTLY to an HTTP/admin tool.
    @require_permission("CAN_MANAGE_RETENTION")
    def trigger_purge_as(self, actor_username: str) -> Dict[str, int]:
        return self.purge_expired_records()

    @require_permission("CAN_MANAGE_RETENTION")
    def trigger_cleanup_as(self, actor_username: str) -> int:
        return self.cleanup_stale_pending_crossings()
