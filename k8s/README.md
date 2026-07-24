# Intelligent National Traffic Enforcement Platform — Kubernetes manifests

Production-hardening pass, Phase 10 (HA / horizontal scaling). Plain
Kubernetes YAML + a `kustomization.yaml` (no Helm — the manifest set is
small enough that a chart would add templating overhead without real
benefit; revisit if per-environment variation grows).

## Validation status (read this before trusting these files)

These manifests were validated for **YAML syntax only**
(`yaml.safe_load_all` on every file — see the repo's final validation run).
**They have NOT been applied to, or tested against, a real Kubernetes
cluster** — no `kubectl`/cluster/API server is available in the sandbox
this was written in. Specifically NOT verified:

- Whether the Kubernetes API actually accepts these object shapes
  (`kubectl apply --dry-run=server` or `--validate` against a real
  API server would catch schema mistakes this review cannot).
- Whether your cluster's CNI enforces `NetworkPolicy` (many don't, by default).
- Whether your cluster has an RWX-capable `StorageClass` (see PVC note below).
- Rolling-update behavior, HPA scaling behavior, and probe timing under
  real load — all tuned by engineering judgment from the app's known
  characteristics, not measured against a live cluster.

Treat this directory as a solid, reviewed starting point — run
`kubectl apply --dry-run=server -k k8s/` against a real cluster (or a local
kind/minikube one) before any production rollout, and load-test the probe
timings under your actual traffic.

## Two known architectural gaps this directory does NOT paper over

1. **SQLite cannot back more than one `app`/`worker` replica.** SQLite's
   file locking is unreliable over network filesystems (see
   `docker-compose.yml`'s comment and `docs/postgres-migration.md`).
   `configmap.yaml` therefore sets `RADAR_DB_BACKEND=postgres`, which
   requires an external PostgreSQL instance you provision separately
   (managed service, or your own StatefulSet/Helm chart — intentionally
   out of scope for *this application's* manifests) and its DSN supplied
   via `secret.yaml`'s `RADAR_POSTGRES_DSN`. The Postgres adapter
   (`core/database_postgres.py`) is implemented and unit-tested against a
   fake connection pool, but **has not been integration-tested against a
   real PostgreSQL server** — see the main final report for what that
   means in practice.

2. **Evidence/photo storage has no distributed object-store adapter yet.**
   `core/object_storage.py` only ships `LocalFilesystemObjectStorage`. For
   multiple `app`/`worker` replicas to see the same evidence files, the
   `archive-storage` PVC (`pvc-archive-storage.yaml`) **must** use a
   ReadWriteMany StorageClass (AWS EFS, Azure Files, NFS, CephFS, ...).
   A default RWO block-storage class will leave the PVC stuck `Pending`
   with more than one node involved. The clean long-term fix is an
   `S3ObjectStorage` adapter implementing the existing `ObjectStorage` ABC
   (`core/object_storage.py`'s docstring documents this as the intended
   extension point) — not implemented in this pass.

## Layout

| File | Purpose |
|---|---|
| `namespace.yaml` | `intep` namespace |
| `configmap.yaml` | Non-secret env config (`RADAR_DB_BACKEND=postgres`, rate limits, retention, ...) |
| `secret.yaml.example` | Template for signing keys + `RADAR_POSTGRES_DSN` — copy, fill in, do not commit |
| `pvc-archive-storage.yaml` | Shared evidence storage — **requires RWX StorageClass**, see above |
| `deployment-app.yaml` | HTTP API (uvicorn), 3 replicas, HPA-scalable, readiness/liveness probes on `/health/ready` and `/health/live` |
| `deployment-worker.yaml` | Background workers (`scripts/run_worker.py`), 2 replicas, safe to scale because job claiming is DB-backed (`migrations/0007_durable_worker_queue.sql`) |
| `service.yaml` | ClusterIP in front of `app` pods |
| `hpa.yaml` | CPU/memory autoscaling for `app` (3-20 replicas); queue-depth-based scaling for `worker` intentionally not set up, see the file's comment |
| `pdb.yaml` | PodDisruptionBudgets so voluntary disruptions (node drains, cluster upgrades) can't take the whole fleet down at once |
| `networkpolicy.yaml` | Default-deny + explicit allow rules; only effective if your CNI enforces `NetworkPolicy` |
| `ingress.yaml.example` | Template — rename once you have a real ingress controller + hostname + TLS cert source |
| `kustomization.yaml` | Ties the above together (excluding the two `.example` templates and `secret.yaml`, which need real values first) |

## Bootstrap sequence

```bash
cp k8s/secret.yaml.example k8s/secret.yaml
# edit k8s/secret.yaml with real RADAR_TOKEN_SIGNING_KEY / RADAR_ENCRYPTION_KEY /
# RADAR_EVIDENCE_SIGNING_KEY_PEM / RADAR_POSTGRES_DSN (or manage the Secret
# via an external secrets operator instead, and skip this file entirely)

# provision PostgreSQL and an RWX StorageClass first — this application's
# manifests deliberately do not include either

kubectl apply -f k8s/secret.yaml
kubectl apply -k k8s/

kubectl -n intep get pods -w
```
