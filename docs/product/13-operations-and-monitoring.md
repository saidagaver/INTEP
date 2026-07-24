# 13. Operations and Monitoring

## Health Checks — Implemented, Validated

- `/health/live` — process liveness (used by Docker/Kubernetes liveness
  probes).
- `/health/ready` — readiness, including database connectivity (used by
  Docker/Kubernetes readiness probes and by the Docker Compose
  PostgreSQL overlay's startup-ordering health check).
- The background worker process (which does not listen on HTTP) is
  health-checked via an exec-based probe
  (`scripts/worker_healthcheck.py`) that verifies a heartbeat file is
  being freshly touched by all live worker threads.

## Metrics — Implemented, Validated

A Prometheus-compatible `/metrics` endpoint exposes request counts,
latency, and error rates with cardinality-safe route-template labels
(e.g. `/api/v1/violations/{id}`, not one label series per distinct
violation ID — an important operational property, since unbounded label
cardinality is a common cause of Prometheus instability in production).

## Logging — Implemented, Validated

Structured, rotating, gzip-compressed application logs
(`radar_sistemi/app/core/logger.py`), with a configurable log level and
retention window. Security-relevant events (permission denials, failed
logins, break-glass activation, evidence access) are additionally
recorded in the database-backed audit log (see
[05-security-architecture.md](05-security-architecture.md)), which is
distinct from application logs and is the authoritative record for
compliance purposes.

## Security Monitoring Dashboard — Implemented, Validated

An in-application dashboard (`security_monitoring_service`) surfaces:
disk usage, unhealthy radar/camera devices, locked accounts, and
security events in the trailing hour — intended for a Security
Administrator or SOC-style operational role, gated behind
`CAN_VIEW_SECURITY_DASHBOARD`.

## Incident and Operations Command — Implemented, Validated (software logic)

For deployments using the national-platform governance layer: an
incident lifecycle (detected → classified → assigned → in-response →
resolved → reviewed), time-windowed alert correlation (grouping related
device incidents into a single root-cause group), shift management, and
maker-checker approval for operational commands (e.g. remotely
restarting a device) — see
[`docs/national-platform.md`](../national-platform.md).

## What a Deploying Organization Must Add

- **Log/metrics aggregation** (e.g. a centralized log pipeline,
  Prometheus + Grafana, or a commercial observability platform) — the
  platform emits logs and metrics in standard formats but does not
  bundle a metrics-storage or dashboarding backend.
- **Alerting rules** on top of the exposed metrics/health checks — the
  platform exposes the signal; routing it to an on-call system (PagerDuty,
  Opsgenie, etc.) is **Customer-Provided**.
- **SOC/monitoring staffing and procedures** — the security monitoring
  dashboard and audit log provide the data; operating a 24/7 monitoring
  function is an organizational responsibility, not a software feature.
