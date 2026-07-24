"""app/api/routers/metrics.py — Prometheus scrape endpoint (Phase 12,
Observability). Deliberately does NOT REQUIRE auth (most Prometheus
scrapers do NOT WORK with a bearer-token flow) — in production this
endpoint should be restricted at the network level (reverse-proxy/
NetworkPolicy), NOT by the application code ITSELF (see the
NetworkPolicy in the k8s/ manifests)."""
from fastapi import APIRouter, Response

from ...core.metrics import render_latest

router = APIRouter(tags=["metrics"])


@router.get("/metrics")
def metrics() -> Response:
    return Response(content=render_latest(), media_type="text/plain; version=0.0.4; charset=utf-8")
