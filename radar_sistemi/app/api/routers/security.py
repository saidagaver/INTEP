"""app/api/routers/security.py — Security Monitoring Dashboard (protected
by RBAC, see `services/security_monitoring_service.py: get_dashboard()`.
Phase 1 audit finding: this method could PREVIOUSLY be called with NO
permission check AT ALL — now it requires
`CAN_VIEW_SECURITY_DASHBOARD`; the HTTP layer does NOT CHANGE this, it
ONLY REFLECTS it)."""
from fastapi import APIRouter, Depends

from ...composition_root import Container
from ..deps import get_container, get_current_actor

router = APIRouter(prefix="/security", tags=["security"])


@router.get("/dashboard")
def get_dashboard(container: Container = Depends(get_container),
                   actor: str = Depends(get_current_actor)) -> dict:
    dashboard = container.security_monitoring_service.get_dashboard(actor)
    return {
        "disk_total_gb": dashboard.disk_total_gb, "disk_used_gb": dashboard.disk_used_gb,
        "disk_free_gb": dashboard.disk_free_gb, "disk_used_percent": dashboard.disk_used_percent,
        "unhealthy_radars": dashboard.unhealthy_radars, "locked_accounts": dashboard.locked_accounts,
        "failed_logins_by_ip_last_hour": dashboard.failed_logins_by_ip_last_hour,
        "security_events_last_hour": dashboard.security_events_last_hour,
    }
