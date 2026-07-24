"""
app/services/security_monitoring_service.py — Security Monitoring.

A real-time "security dashboard" — collects ACTUAL data within the
limits of the current system (single process, no external monitoring
tools):
  - Disk usage (`shutil.disk_usage`, stdlib)
  - Radar health (`RadarRepository.list_unhealthy`)
  - Failed login attempts in the last N hours (grouped by IP)
  - Currently locked accounts
  - Count of `SECURITY`-category audit events in the last N hours
    (permission violations, rate-limit blocks, etc.)

Metrics such as CPU/RAM/API-attack counters are only meaningful when an
ACTUAL server/API layer exists — this prototype does NOT have one (see
README), so they are NOT INCLUDED HERE (showing empty/fake numbers would
create a FALSE SENSE OF SECURITY).
"""
import shutil
from dataclasses import dataclass
from datetime import timedelta
from typing import List, Optional

from ..security.rbac import require_permission
from ..utils.datetime_utils import now_azt


@dataclass
class SecurityDashboard:
    disk_total_gb: float
    disk_used_gb: float
    disk_free_gb: float
    disk_used_percent: float
    unhealthy_radars: list
    locked_accounts: List[str]
    failed_logins_by_ip_last_hour: dict
    security_events_last_hour: int


class SecurityMonitoringService:
    def __init__(self, radar_repository, admin_repository, audit_repository, db_path: str,
                 authorization_service: Optional[object] = None):
        self.radar_repository = radar_repository
        self.admin_repository = admin_repository
        self.audit_repository = audit_repository
        self.db_path = db_path
        self.authorization_service = authorization_service

    def _disk_usage(self):
        try:
            total, used, free = shutil.disk_usage(".")
        except OSError:
            return 0.0, 0.0, 0.0, 0.0
        gb = 1024 ** 3
        used_percent = (used / total * 100) if total else 0.0
        return total / gb, used / gb, free / gb, used_percent

    # This dashboard EXPOSES locked account names,
    # failed login IPs, and radar health details — PREVIOUSLY it could be
    # called WITHOUT any actor/permission check.
    @require_permission("CAN_VIEW_SECURITY_DASHBOARD")
    def get_dashboard(self, actor_username: str) -> SecurityDashboard:
        total_gb, used_gb, free_gb, used_pct = self._disk_usage()
        one_hour_ago = (now_azt() - timedelta(hours=1)).isoformat()

        unhealthy = [dict(r) for r in self.radar_repository.list_unhealthy()]

        failed_by_ip = {}
        for row in self.admin_repository.db.execute(
            """SELECT ip, COUNT(*) AS cnt FROM LoginHistory
               WHERE success = 0 AND attempted_at >= ? AND ip IS NOT NULL
               GROUP BY ip ORDER BY cnt DESC""",
            (one_hour_ago,),
        ).fetchall():
            failed_by_ip[row["ip"]] = row["cnt"]

        locked = [row["username"] for row in self.admin_repository.db.execute(
            "SELECT username FROM Admin WHERE lock_until IS NOT NULL AND lock_until > ?",
            (now_azt().isoformat(),),
        ).fetchall()]

        security_event_row = self.audit_repository.db.execute(
            "SELECT COUNT(*) AS c FROM AuditLog WHERE action LIKE 'SECURITY.%' AND ts >= ?",
            (one_hour_ago,),
        ).fetchone()

        return SecurityDashboard(
            disk_total_gb=round(total_gb, 2), disk_used_gb=round(used_gb, 2),
            disk_free_gb=round(free_gb, 2), disk_used_percent=round(used_pct, 1),
            unhealthy_radars=unhealthy, locked_accounts=locked,
            failed_logins_by_ip_last_hour=failed_by_ip,
            security_events_last_hour=security_event_row["c"],
        )
