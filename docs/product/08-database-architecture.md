# 8. Database Architecture

For the SQLite → PostgreSQL migration procedure, see
[`docs/postgres-migration.md`](../postgres-migration.md).

## Dual Backend Design — Implemented, Validated

The Intelligent National Traffic Enforcement Platform implements two interchangeable database backends behind a
shared `DatabaseLike` interface:

- **SQLite** (`core/database.py`) — the default backend. Suited to
  local development, evaluation, demonstration, and single-host
  production deployment. Uses a bounded write-transaction semaphore and
  a cursor-materialization strategy to remain correct under concurrent
  writers (verified at up to 200 concurrent writers with zero errors —
  see [15-testing-and-validation.md](15-testing-and-validation.md)).
- **PostgreSQL** (`core/database_postgres.py`) — for horizontally
  scaled, multi-instance production deployment. Selected via
  `RADAR_DB_BACKEND=postgres`. Validated against a real, containerized
  PostgreSQL 16.14 server (see
  [15-testing-and-validation.md](15-testing-and-validation.md)).

Repositories and services are written once against the shared interface
and are unaware of which backend is active — switching backends is a
configuration change, not a code change.

## Schema — Implemented, Validated

- 56 tables, covering the full domain: violation processing (radars,
  roads, segments, vehicle passes, violations, law articles), the
  vehicle/owner registry, national-platform governance (cameras, CV
  detection events, AI models, IAG grants, break-glass activations,
  access certification, data governance, operations command/incidents),
  identity and access (admins, roles, permissions, sessions, OTP
  challenges), and audit/evidence (audit log, evidence chain, custody
  log).
- Real foreign keys with `CHECK`/`UNIQUE`/`ON DELETE`/`ON UPDATE`
  constraints, rather than implicit/unenforced relationships.
- Versioned migrations (`migrations/0001` through `0007`) are the single
  source of truth for the schema; `schema.sql` and `schema_postgres.sql`
  are generated reference snapshots for each backend.
- Approximately 26 indexes supporting the query patterns used by the
  service layer.

## Transactions — Implemented, Validated

- Real SAVEPOINT-based nested transactions on both backends — a service
  can open an outer transaction and safely roll back an inner operation
  without discarding the outer one.
- Retry-on-lock with exponential backoff for transient contention.

## Concurrency — Validated

- SQLite: a bounded concurrent-writer semaphore (default: 2 concurrent
  write transactions) prevents the connection-pool corruption defect
  found under sustained high write load during load testing.
- PostgreSQL: validated at 20 concurrent writer threads with zero
  errors, using a PostgreSQL advisory lock to serialize first-time
  schema bootstrap between the API and worker processes so they cannot
  race to create the schema concurrently.

## Idempotency — Implemented, Validated

Every ingested vehicle-pass event carries a deduplication key. A
retried/duplicate transmission from a radar or camera device (a normal
occurrence on unreliable networks) does not create a duplicate
violation. This is enforced identically on both backends via a portable
`ON CONFLICT` clause (rewritten from SQLite-specific `INSERT OR
REPLACE`/`INSERT OR IGNORE` syntax during PostgreSQL validation).

## Data Retention — Implemented, Validated

A configurable retention policy purges aged records (login history,
health telemetry, stale route cache) on a schedule or on demand by an
authorized administrator, with the purge action itself recorded in the
audit trail. Audit log retention is independently configurable and
defaults to 10 years (3650 days).

## What Is Explicitly Not Included

- No built-in read-replica or multi-region replication configuration —
  PostgreSQL's own replication features can be layered on by the
  deploying organization's database infrastructure team, but this is
  not something the application configures itself.
- No automatic schema-migration rollback tooling beyond what the
  migration runner provides — see
  [14-backup-and-disaster-recovery.md](14-backup-and-disaster-recovery.md).
