"""
app/api/routers/health.py — observability endpoints so no orchestrator
(Kubernetes/systemd/load balancer) has to route TRAFFIC blindly: it can
know whether the process ITSELF is healthy (liveness) and whether its
REAL dependencies (the database) are reachable (readiness). These
endpoints do NOT CREATE ANY NEW LOGIC — they ONLY call the existing
`Database.execute()`.
"""
from fastapi import APIRouter, Depends, Response, status

from ...composition_root import Container
from ..deps import get_container
from ..schemas import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthResponse)
def liveness() -> HealthResponse:
    """Is the process ALIVE? No external dependency is CHECKED here (see
    `/health/ready` for the DB check) — this ONLY answers the question
    "can this process respond" (classic k8s liveness probe semantics)."""
    return HealthResponse(status="ok", version="4.0.0")


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness(response: Response, container: Container = Depends(get_container)) -> ReadinessResponse:
    """Is the process READY TO RECEIVE TRAFFIC? The database connection
    is actually checked (`SELECT 1`) — if it fails, 503 is returned so
    the load balancer TAKES this instance OUT of rotation."""
    checks = {}
    overall_ok = True
    try:
        container.db.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 — EVERY DB error must be treated as "not ready"
        checks["database"] = f"error: {exc}"
        overall_ok = False

    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(status="ok" if overall_ok else "not_ready", checks=checks)
