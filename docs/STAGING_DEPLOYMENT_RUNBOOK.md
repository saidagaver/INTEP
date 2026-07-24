# Intelligent National Traffic Enforcement Platform — Remote PostgreSQL Staging Deployment Runbook

This is an operational runbook for deploying the Platform to a **real,
remote PostgreSQL staging environment** — a separate remote host/cluster
that this codebase has not itself been deployed to. This is distinct
from, and a step beyond, the **local** PostgreSQL integration validation
already performed via `docker-compose.postgres.yml` (a real, containerized
PostgreSQL 16.14 server, run on the same machine as the application) —
see [`docs/product/15-testing-and-validation.md`](product/15-testing-and-validation.md)
for that validated result. This runbook's "UNVERIFIED" labels refer
specifically to a genuinely separate remote host/cluster, not to
PostgreSQL itself as a backend.

**Read this first**: every step below is labeled with where it was actually
exercised:

- **LOCAL VERIFIED** — run and passed on a local machine (either against
  SQLite, or against the real, local, dockerized PostgreSQL 16.14
  overlay — see [`docs/postgres-migration.md`](postgres-migration.md)).
- **LOCAL DOCKER** — a Docker/Compose flow, run and verified locally, but
  not on a genuinely separate remote host.
- **REMOTE STAGING** — steps only meaningful once you have a real,
  separate staging host/cluster; **UNVERIFIED by this pass** — no such
  remote infrastructure was available. Do not read "documented" as
  "tested," and do not read "the local Docker Postgres overlay was
  validated" as equivalent to "a real remote staging deployment was
  validated" — they are different claims.
- **PRODUCTION** — additional steps that apply beyond staging; called out
  explicitly where staging and production diverge.

See [`docs/product/15-testing-and-validation.md`](product/15-testing-and-validation.md)
for the current, reproducible validation results.

---

## 1. Required infrastructure — REMOTE STAGING

Provision before starting:

1. A PostgreSQL server, version 13+ (any managed service — RDS, Cloud SQL,
   Azure Database for PostgreSQL — or self-hosted). The Platform's adapter
   (`radar_sistemi/app/core/database_postgres.py`) uses `psycopg2` and
   plain SQL; no Postgres-specific extensions are required.
2. A host/cluster to run the `app` (HTTP API) and `worker` (background
   jobs) containers — a single VM with Docker, or a Kubernetes cluster
   (manifests in `k8s/`, see §6).
3. Persistent storage for `RADAR_ARCHIVE_STORAGE_DIR` (evidence/photo
   files). **If running more than one `app`/`worker` replica, this must be
   a shared, ReadWriteMany-capable store** (NFS, EFS, Azure Files, S3 via a
   new adapter — see `k8s/README.md` §"known architectural gaps", not yet
   implemented). A single-replica staging deployment can use local disk.
4. Network connectivity from the app/worker host(s) to PostgreSQL on port
   5432 (or your configured port), with TLS available if the provider
   supports/requires it (`sslmode` is set via the DSN, see §3).

## 2. Required environment variables — REMOTE STAGING

Base template: `.env.example` in the repo root. Copy it and fill in the
following for a Postgres-backed staging deployment (do not commit the
filled-in file):

```bash
cp .env.example .env.staging
```

| Variable | Staging value | Notes |
|---|---|---|
| `RADAR_ENV` | `staging` | Enables production-grade fail-fast checks (see `config/settings.py`) for anything other than `development`/`test`. |
| `RADAR_DB_BACKEND` | `postgres` | Switches `composition_root.py` to `PostgresDatabase`. |
| `RADAR_POSTGRES_DSN` | `postgresql://<user>:<pass>@<host>:5432/<db>?sslmode=require` | **Required** when `RADAR_DB_BACKEND=postgres` — app fails fast at startup if missing (see `config/settings.py`). Use `sslmode=require` or stronger for any network-reachable Postgres. |
| `RADAR_DB_POOL_SIZE` | e.g. `10` | Passed straight to `psycopg2.pool.ThreadedConnectionPool`'s max size. |
| `RADAR_POSTGRES_STATEMENT_TIMEOUT_MS` | `30000` (default) | Server-side statement timeout. |
| `RADAR_TOKEN_SIGNING_KEY` | random 32+ byte secret | **Required in non-development envs** — app refuses to start with an auto-generated key outside `development`/`test` (see settings.py "Automatic temporary keys are not allowed"). Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `RADAR_ENCRYPTION_KEY` | random 32+ byte secret | Same requirement as above. |
| `RADAR_EVIDENCE_SIGNING_KEY_PEM` | a real RSA private key PEM | Same requirement as above — signs evidence records. Must be RSA (`RSASigningAdapter` only supports RSA-PSS+SHA256, see `security/kms_adapter.py`) — EC/Ed25519 keys are rejected at startup. Generate with `openssl genrsa 2048`. |
| `RADAR_ARCHIVE_STORAGE_DIR` | path to mounted persistent storage | See §1.3. |
| `RADAR_LOG_DIR` | path to mounted persistent (or log-shipped) storage | |

All other variables in `.env.example` (rate limits, password policy,
retention windows, OTP settings) have reasonable defaults and are
optional to override for staging.

**Secrets management**: for anything beyond a quick smoke-test staging
box, do not pass these as plain `.env` files on disk — use your platform's
secret store (Kubernetes `Secret` — see `k8s/secret.yaml.example` — a cloud
provider's secrets manager, or Docker Swarm secrets) and inject as
environment variables at container start.

## 3. PostgreSQL setup — REMOTE STAGING (UNVERIFIED — REQUIRES REAL INFRASTRUCTURE)

1. Create the target database and a role with `CREATE`/`INSERT`/`UPDATE`/
   `DELETE`/`SELECT` on it:
   ```sql
   CREATE DATABASE radar_staging;
   CREATE USER radar_app WITH PASSWORD '<generate a real secret>';
   GRANT ALL PRIVILEGES ON DATABASE radar_staging TO radar_app;
   ```
2. Confirm connectivity from a machine that can reach the app host:
   ```bash
   psql "postgresql://radar_app:<password>@<host>:5432/radar_staging?sslmode=require" -c "SELECT 1;"
   ```
3. **This exact SQL flow (a fresh `CREATE DATABASE`/`CREATE USER` on a
   genuinely remote, networked PostgreSQL server) has not been executed
   as part of this pass** — no remote PostgreSQL instance was available.
   What HAS been directly validated: `radar_sistemi/app/core/
   database_postgres.py` was run against a real, containerized
   PostgreSQL 16.14 server (`docker-compose.postgres.yml`), including
   schema bootstrap, real CRUD, transaction commit/rollback, nested
   SAVEPOINT rollback, 20 concurrent writer threads with zero errors, and
   end-to-end duplicate-event idempotency — see
   `docs/postgres-migration.md` §1-2 and
   `docs/product/15-testing-and-validation.md` for the full result and
   the real defects this validation found and fixed (a missing
   `.execute()` on the raw psycopg2 connection, `.lastrowid` always
   `None`, a cross-backend exception-handling gap, and others). What
   remains genuinely unverified is locking/MVCC/latency behavior
   specifically over a **real network** to a **remote** server (as
   opposed to a local container) and at a **remote-staging traffic
   scale** — see §9.

## 4. Database initialization — REMOTE STAGING

The canonical schema source is `migrations/*.sql`, applied via the
migrator (works against either backend, since `Database`/`PostgresDatabase`
expose the same `execute()`/`transaction()` interface — see §5). A
generated `schema_postgres.sql` also exists as a **reference document
only** (mechanically translated from `schema.sql`, `AUTOINCREMENT` →
`BIGSERIAL`, triggers hand-replaced) — regenerate it if `schema.sql`
changes:

```bash
python scripts/generate_postgres_schema.py   # writes schema_postgres.sql — reference only, not applied directly
```

Do **not** apply `schema_postgres.sql` directly as your initialization
path — use the migration runner in §5, which is the same mechanism
exercised by the test suite and keeps `applied_migrations` bookkeeping
consistent for both backends.

## 5. Migration execution — REMOTE STAGING

```bash
export RADAR_ENV=staging
export RADAR_DB_BACKEND=postgres
export RADAR_POSTGRES_DSN="postgresql://radar_app:<password>@<host>:5432/radar_staging?sslmode=require"
# ... plus RADAR_TOKEN_SIGNING_KEY / RADAR_ENCRYPTION_KEY / RADAR_EVIDENCE_SIGNING_KEY_PEM

python scripts/migrate.py --status   # show which migrations (if any) are already applied
python scripts/migrate.py            # apply all pending migrations
```

`scripts/migrate.py` calls `apply_pending_migrations()` (`core/migrator.py`),
which is backend-agnostic — it was exercised in this pass only against
SQLite (**LOCAL VERIFIED** — see `tests/integration/core/test_migrator.py`).
Running it against a
real Postgres DSN for the first time is itself part of this checklist —
**REMOTE STAGING, UNVERIFIED**.

## 6. Application deployment

### 6a. Docker Compose (single host) — LOCAL DOCKER (validated locally; not yet run on a remote staging host)

`docker-compose.yml` in the repo root is documented as a **local
development/demo** topology (SQLite, single host) — see its own header
comment. For a real Postgres-backed staging deployment, override the
backend-related environment variables:

```bash
cp .env.example .env
# fill in RADAR_DB_BACKEND=postgres, RADAR_POSTGRES_DSN, and the three
# required secrets (§2)
docker compose up --build -d
docker compose logs -f app
```

### 6b. Kubernetes (multi-replica, recommended for staging that mirrors production) — REMOTE STAGING (UNVERIFIED — REQUIRES REAL KUBERNETES CLUSTER)

Manifests: `k8s/`. Already configured for `RADAR_DB_BACKEND=postgres` in
`k8s/configmap.yaml` (SQLite cannot back more than one replica — see
`k8s/README.md`). These manifests were validated for **YAML syntax only**
(`yaml.safe_load_all`, all files parse) — never applied to a real cluster.

```bash
cp k8s/secret.yaml.example k8s/secret.yaml
# edit k8s/secret.yaml: RADAR_TOKEN_SIGNING_KEY, RADAR_ENCRYPTION_KEY,
# RADAR_EVIDENCE_SIGNING_KEY_PEM, RADAR_POSTGRES_DSN

kubectl apply --dry-run=server -k k8s/   # validate against the real API server BEFORE applying for real
kubectl apply -f k8s/secret.yaml
kubectl apply -k k8s/

kubectl -n intep get pods -w
kubectl -n intep logs -f deployment/intep-app
```

Before trusting this in staging, also review `k8s/README.md`'s two
documented architectural gaps (SQLite/single-replica note is not
applicable once `RADAR_DB_BACKEND=postgres`; the evidence-storage RWX
requirement still applies if running >1 replica).

## 7. Health verification — REMOTE STAGING / LOCAL DOCKER

Once the app container/pod is running:

```bash
curl -f https://<staging-host>/health/live     # process is up
curl -f https://<staging-host>/health/ready     # DB connectivity + migrations check
curl -f https://<staging-host>/metrics          # Prometheus-format metrics
```

`/health/live` and `/health/ready` are what the Dockerfile `HEALTHCHECK`
and the Kubernetes readiness/liveness probes (`k8s/deployment-app.yaml`)
already use — **LOCAL VERIFIED** against both SQLite
(`tests/e2e/test_health.py`) and, for `/health/ready`'s real database
connectivity check, against the local, containerized PostgreSQL overlay
(`docker-compose.postgres.yml`'s `depends_on: condition: service_healthy`
gating on this exact endpoint). Running these endpoints behind a real
remote load balancer/ingress on a genuinely remote host remains
**REMOTE STAGING, UNVERIFIED**.

## 8. Smoke testing — REMOTE STAGING

Use the new remote-target load-test tool (`scripts/remote_load_test.py`,
added this pass — see §12 below for full detail):

```bash
export RADAR_LOAD_TEST_USERNAME=<a real staging admin/user>
export RADAR_LOAD_TEST_PASSWORD=<...>
python scripts/remote_load_test.py \
    --base-url https://<staging-host> \
    --confirm-target <staging-host> \
    --scenario smoke
```

This hits `/health/live`, `/health/ready`, `/metrics`, and one
authenticated read — no state mutation. Confirm all return 2xx before
proceeding to load testing.

## 9. Load testing — REMOTE STAGING

Once smoke testing passes and you have a real `radar_code` registered on
staging (register one via the API or an admin seed step first — the
remote tool deliberately does not seed data itself, see its own
docstring):

```bash
python scripts/remote_load_test.py --base-url https://<staging-host> \
    --confirm-target <staging-host> --scenario low --radar-code <RADAR-CODE>
# then, if that's clean:
python scripts/remote_load_test.py --base-url https://<staging-host> \
    --confirm-target <staging-host> --scenario medium --radar-code <RADAR-CODE>
# only once medium is clean, and only if staging is provisioned to take it:
python scripts/remote_load_test.py --base-url https://<staging-host> \
    --confirm-target <staging-host> --scenario high --radar-code <RADAR-CODE>
```

The in-process harness (`tests/performance/load_test.py`) has been
verified at concurrency=100 with **0 failures across all 6 scenarios**
(**LOCAL VERIFIED**, in-process ASGI transport against SQLite) — that
confirms the application's own concurrency handling (writer-gate, cursor
materialization, idempotency) is sound. Separately, the PostgreSQL
backend has been validated at 20 concurrent writer threads with zero
errors against the local, containerized PostgreSQL overlay (**LOCAL
VERIFIED** — see `docs/product/15-testing-and-validation.md`). Neither
of these exercises real network latency, a real load balancer, or
PostgreSQL locking/MVCC behavior under contention **at remote-staging
scale over a real network**. The remote tool above closes that
specific gap once you have a real remote target — running it is
**REMOTE STAGING, UNVERIFIED by this pass** (no external target existed
to run it against).

## 10. Monitoring — REMOTE STAGING

- Point Prometheus (or your metrics platform) at `GET /metrics`.
- Ship `RADAR_LOG_DIR` structured logs (JSON) to your log aggregator.
- Audit logs (`AuditLog` table) and evidence-signing integrity are
  application-level, queryable via the API — no separate export step
  exists yet; if your compliance requirements need a continuous audit-log
  export pipeline, that is a REMAINING GAP, not implemented in this pass.
- Confirm no secrets appear in logs (**LOCAL VERIFIED** this pass by code
  review of `api/errors.py`, `services/authentication_service.py`, and the
  structured logger configuration — passwords/tokens/private keys are
  never interpolated into log messages).

## 11. Backup — REMOTE STAGING / LOCAL VERIFIED (SQLite only)

`scripts/backup.py` uses SQLite's native `.backup()` API — **it only
works against the SQLite backend**. For a Postgres-backed staging/
production deployment, use your PostgreSQL provider's own backup
mechanism (managed automated backups, `pg_dump`/`pg_basebackup`, or a
provider-specific snapshot feature) — **this is a known gap**: the Platform
does not ship a Postgres-native backup script in this pass. Track this as
a required follow-up before production sign-off if backups are provider-
managed but untested, or before relying on this application's own backup
tooling for a Postgres deployment.

The SQLite path was re-verified this pass with a full, real round-trip:

```bash
python scripts/verify_backup_restore.py
```

`[5/5] Tampered backup was CORRECTLY REJECTED` — real backup,
real restore, real row-count-equality check, real tamper-detection
negative test, **LOCAL VERIFIED**, exit 0.

## 12. Restore — REMOTE STAGING / LOCAL VERIFIED (SQLite only)

```bash
python scripts/restore.py <backup_path.db> [target_db_path]
```

Rejects a tampered/corrupted backup (HMAC signature check against
`RADAR_TOKEN_SIGNING_KEY`) before copying anything into place — verified
by the negative-test step of `scripts/verify_backup_restore.py` above.
For Postgres, use your provider's restore mechanism (see §11).

## 13. Rollback

- **Docker Compose**: `docker compose down`, redeploy the previous image
  tag (`docker compose up --build -d` with `image:` pinned to the prior
  tag), migrations are additive/forward-only (no down-migrations exist in
  `migrations/` — a schema rollback requires a real Postgres backup
  restore to a pre-migration snapshot, see §12's caveat).
- **Kubernetes**: `kubectl -n intep rollout undo deployment/intep-app`
  (and `deployment/intep-worker` if it also changed) — relies on the
  deployment's revision history, standard Kubernetes behavior, not
  specific to this app. **UNVERIFIED — REQUIRES REAL KUBERNETES CLUSTER.**
- If a bad migration was applied: there is no automated down-migration
  path (see `core/migrator.py` — forward-only by design, consistent with
  the "no destructive automatic schema changes" principle). Recovery
  requires restoring the pre-migration backup.

## 14. Shutdown

- **Docker Compose**: `docker compose down` (add `-v` only if you
  intentionally want to discard the named volume — do not do this against
  a staging box holding real evidence data without confirming first).
- **Kubernetes**: `kubectl -n intep scale deployment/intep-app
  deployment/intep-worker --replicas=0`, or `kubectl delete -k k8s/` to
  tear down fully (leaves the PVC and any external Postgres untouched —
  those are provisioned/owned outside these manifests, see §1).
- The app has no special in-process shutdown sequence beyond what
  `uvicorn`/the worker's `SIGTERM` handler (`scripts/run_worker.py`,
  `_stop()`) already provide — workers exit their loop and call `.stop()`
  on each background worker cleanly.

## 15. Cleanup

- Drop the staging database only if it's genuinely disposable: `DROP
  DATABASE radar_staging;` — irreversible, confirm no one needs the data
  first.
- Remove any `k8s/secret.yaml`/`.env`/`.env.staging` files containing real
  secrets from any machine they were copied to; rotate the secrets if a
  staging environment is being permanently decommissioned and the same
  keys were ever reused elsewhere (they should not be, but confirm).
- Local Docker: `docker compose down -v` removes the named volume
  (evidence/log data) — irreversible.

---

## Summary: what's genuinely ready vs. what staging deployment itself must verify

| Area | Status |
|---|---|
| Application code path for Postgres (`PostgresDatabase`, adapter, SAVEPOINT nesting) | **LOCAL VERIFIED** against a real, containerized PostgreSQL 16.14 server (schema bootstrap, CRUD, transactions, nested SAVEPOINT rollback, 20 concurrent writers, duplicate-event idempotency — see `docs/postgres-migration.md` and `docs/product/15-testing-and-validation.md`). **Not yet run against a genuinely remote, separately-hosted PostgreSQL server.** |
| SQLite concurrency (writer-gate, cursor materialization) | LOCAL VERIFIED — 0 failures across 6 load-test scenarios at concurrency=100. |
| Security (rate limiting, headers, password hashing, token scheme, RBAC) | LOCAL VERIFIED by code review, regression tests, and an automated RBAC-coverage gate — not a substitute for an external penetration test. |
| Backup/restore | LOCAL VERIFIED for SQLite (real round-trip + tamper detection). **No Postgres-native backup tooling shipped** — use your provider's mechanism. |
| Docker | LOCAL VERIFIED — built and run locally (both the SQLite default composition and the PostgreSQL validation overlay); **not yet built or run on a genuinely remote staging host.** |
| Kubernetes | YAML syntax validated only; **never applied to a real cluster.** |
| Remote load testing | Tooling built (`scripts/remote_load_test.py`); **never executed against a real remote target** (none available). |

**Exact next step for a real remote PostgreSQL staging deployment**:
provision a genuinely remote PostgreSQL instance (§1/§3), run the
migration step (§5) against it for the first time, then run the smoke
test (§8) — that single sequence is what converts every "REMOTE STAGING,
UNVERIFIED" line above into a verified result. The local Docker/
PostgreSQL validation already completed (see
`docs/product/15-testing-and-validation.md`) substantially de-risks this
step, since it has already exercised the same application code path
against real PostgreSQL wire behavior — what remains is specifically the
network/infrastructure dimension of a genuinely remote deployment.
