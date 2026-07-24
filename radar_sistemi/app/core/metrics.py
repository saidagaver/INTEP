"""
app/core/metrics.py — Prometheus-compatible in-process metrics.

Production-hardening pass (Phase 12, Observability). This module uses the
REAL, battle-tested `prometheus_client` library (INSTEAD OF hand-writing
the Prometheus text format — this is the SAME engineering decision as
using a battle-tested library for `cryptography`, see the comment in
requirements.txt). Metrics are exposed at the `/metrics` endpoint (see
`app/api/routers/metrics.py`) in a format Prometheus/Grafana CAN SCRAPE.

**What IS MEASURED**:
  - HTTP requests: count, duration (histogram), by status code (`api/middleware.py`)
  - Radar pass processing: count, duration, duplicate/idempotent-no-op count (`traffic_processing_service.py`)
  - Worker queues: queue length, dead-letter count, attempt count (`workers/base_worker.py`)
  - DB connection pool: wait time, exhaustion count (`core/database.py`)
  - Authentication: failed login count, rate-limit blocks (`authentication_service.py`)

**What is NOT measured (deliberately)**: CPU/RAM (this is the job of
`node_exporter`/the orchestrator, NOT the application code — Prometheus's
own best-practice recommendation)."""
from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

REGISTRY = CollectorRegistry()

# NOTE: HELP texts are DELIBERATELY in English (unlike the rest of the
# code) — the Prometheus text exposition format DOES SUPPORT UTF-8, BUT
# some scraper/dashboard tools work more reliably with ASCII; this is a
# broad-compatibility choice for the monitoring INFRASTRUCTURE, not a
# style decision.

http_requests_total = Counter(
    "radar_http_requests_total", "Total HTTP requests",
    ["method", "path", "status"], registry=REGISTRY,
)

http_request_duration_seconds = Histogram(
    "radar_http_request_duration_seconds", "HTTP request duration in seconds",
    ["method", "path"], registry=REGISTRY,
)

radar_passes_processed_total = Counter(
    "radar_passes_processed_total", "Total radar pass events processed", registry=REGISTRY,
)

radar_passes_duplicate_total = Counter(
    "radar_passes_duplicate_total",
    "Radar pass events rejected as idempotent duplicates", registry=REGISTRY,
)

violations_created_total = Counter(
    "radar_violations_created_total", "Total violations created", ["violation_type"], registry=REGISTRY,
)

worker_jobs_total = Counter(
    "radar_worker_jobs_total", "Background worker job outcomes", ["worker", "outcome"], registry=REGISTRY,
)

worker_dead_letter_gauge = Gauge(
    "radar_worker_dead_letters", "Current dead-letter count per worker", ["worker"], registry=REGISTRY,
)

db_pool_exhausted_total = Counter(
    "radar_db_pool_exhausted_total", "DB connection pool exhaustion events", registry=REGISTRY,
)

auth_failed_logins_total = Counter(
    "radar_auth_failed_logins_total", "Failed login attempts", registry=REGISTRY,
)

auth_rate_limit_blocks_total = Counter(
    "radar_auth_rate_limit_blocks_total", "Requests blocked by rate limiting", ["scope"], registry=REGISTRY,
)


def render_latest() -> bytes:
    """Prometheus text-exposition-format output for `/metrics` (see
    `app/api/routers/metrics.py`)."""
    return generate_latest(REGISTRY)
