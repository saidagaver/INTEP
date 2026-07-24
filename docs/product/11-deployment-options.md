# 11. Deployment Options

## Option A — Local Development / Evaluation (SQLite, Single Host)

```bash
cp .env.example .env
docker compose up --build
```

Runs the API and background worker against a SQLite database on a
Docker named volume. Suited to evaluation, demonstration, and
development. **Implemented, Validated** (full test suite passes; used
by the reference demo — see [demo/README.md](demo/README.md)).

## Option B — PostgreSQL Integration Validation Overlay

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up -d --build
```

Layers a real, containerized PostgreSQL 16 service on top of Option A,
with health-check-gated startup ordering. Intended for integration
validation and as a template for a PostgreSQL-backed production
deployment. **Implemented, Validated** — see
[15-testing-and-validation.md](15-testing-and-validation.md).

## Option C — Kubernetes (Production-Style Topology)

Manifests under `k8s/` provide a Deployment, Service, HorizontalPodAutoscaler,
PodDisruptionBudget, NetworkPolicy, PersistentVolumeClaim, ConfigMap,
Secret, and Ingress templates, configured for `RADAR_DB_BACKEND=postgres`.
See `k8s/README.md` for the exact validation status. **Syntax-validated
only** — these manifests have not been applied against a live Kubernetes
cluster as part of this delivery. Deploying to a real cluster (selecting
a specific ingress controller, cert-manager configuration, storage
class, and cloud-provider-specific settings) is a
**Customer-Provided** infrastructure exercise, using these manifests as
a starting template.

## Choosing a Backend for Production

| Factor | SQLite | PostgreSQL |
|---|---|---|
| Deployment scale | Single host | Multi-instance / horizontally scaled |
| Concurrent write load | Bounded (semaphore-limited; validated to 200 concurrent writers with zero errors) | Higher (validated to 20 concurrent writer threads with zero errors; PostgreSQL's own MVCC model scales further) |
| Operational complexity | Minimal (a single file) | Requires a managed or self-operated PostgreSQL instance |
| Recommended for | Pilots, single-site deployments, evaluation | Production, multi-agency, or high-throughput deployments |

See [`docs/postgres-migration.md`](../postgres-migration.md) for the
migration procedure between backends.

## Infrastructure Sizing

See [`docs/infrastructure.md`](../infrastructure.md) for detailed sizing
guidance (CPU/memory/storage recommendations by expected event volume).
