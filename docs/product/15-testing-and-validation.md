# 15. Testing and Validation

This document states only what has been directly, empirically verified,
with the exact commands to reproduce each result. It supersedes any
earlier internal statement that PostgreSQL integration testing "has not
been performed" — that was true at an earlier point in this platform's
engineering history and is not true of the current codebase.

## Automated Test Suite — Validated

```
pytest -q --cache-clear
```

Result at last validation: **348 passed, 9 skipped**. The 9 skipped
tests are the real (non-mocked) PostgreSQL integration tests in
`tests/integration/core/test_database_postgres_live.py`, which skip
automatically when the `RADAR_POSTGRES_TEST_DSN` environment variable
is not set (i.e. when no real PostgreSQL server is available to the test
run) — they are not skipped due to a known failure.

The suite is organized by category: `unit/`, `integration/` (further
split into `core/`, `services/`, `repositories/`, `national_platform/`,
`scripts/`, `workers/`), `security/`, `concurrency/`, `performance/`,
and `e2e/`.

## PostgreSQL Integration Validation — Validated

```
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up -d postgres
RADAR_POSTGRES_TEST_DSN=postgresql://radar:radar_dev_password_change_me@localhost:5432/radar \
    pytest tests/integration/core/test_database_postgres_live.py -v
```

Result: **9/9 tests passed**, run twice to confirm determinism, against
a real, containerized **PostgreSQL 16.14** server — no mocks, no fakes.
This test file deliberately does not use the shared `:memory:` SQLite
test fixture (which assumes per-test isolation); instead every test
generates its own randomized/UUID-based identifiers so tests can run
safely against the single, shared, persistent PostgreSQL instance. What
was directly exercised:

- Schema bootstrap against an empty database, including the 56-table
  schema and its foreign-key/constraint graph.
- Real CRUD operations through the repository layer.
- Transaction commit and rollback.
- Nested transactions via SAVEPOINT (an inner rollback does not discard
  an outer, still-open transaction).
- 20 concurrent writer threads, verified for zero errors and correct
  final state.
- Advisory-lock-based bootstrap serialization (simulating the API and
  worker processes racing to bootstrap an empty database
  simultaneously).
- End-to-end duplicate vehicle-pass idempotency (a retried event does
  not create a duplicate violation), specifically re-verified on
  PostgreSQL after this exact guarantee was found to be broken on that
  backend during initial validation (a PostgreSQL-specific exception
  type was not being recognized by repository code written against
  SQLite's exception hierarchy) and fixed.

## Static Type Checking — Validated

```
mypy radar_sistemi/
```

Result: **0 errors across 135 source files.** The configuration
(`pyproject.toml: [tool.mypy]`) uses `check_untyped_defs = true` with a
moderate (not yet `strict = true`) baseline — see the configuration
file's own comments for the documented rationale and the incremental
path to full strict mode.

## Static Analysis — Validated

```
ruff check .
```

Result: **all checks passed**, 0 findings. This is a hard gate in CI
(`.github/workflows/ci.yml`), not an informational check only.

## RBAC Coverage — Validated

```
pytest tests/security/test_authorization_coverage.py -v
```

An AST-walking regression test scans every service-layer method and
fails if a privileged operation lacks an explicit permission check —
this is re-run on every CI build, not a one-time manual audit.

## Load Testing — Validated (SQLite backend)

`tests/performance/load_test.py` exercises six realistic traffic
scenarios. This testing directly informed two concurrency fixes: a
bounded write-transaction semaphore for the SQLite backend (root-causing
a connection-pool corruption defect under sustained high write load) and
the PostgreSQL advisory-lock bootstrap fix described above.

## Backup/Restore Verification — Validated

`scripts/verify_backup_restore.py` performs an automated round-trip
(backup → restore → compare) including a negative test that a
deliberately tampered backup is detected and rejected. See
[14-backup-and-disaster-recovery.md](14-backup-and-disaster-recovery.md).

## What Has Not Been Validated

- **Kubernetes manifests** (`k8s/`) are syntax-validated only — they
  have not been applied against a live Kubernetes cluster as part of
  this delivery.
- **No load testing has been performed against the PostgreSQL backend**
  at the scale exercised against SQLite — PostgreSQL concurrency
  validation to date covers correctness (20 concurrent writers, zero
  errors) but not a dedicated throughput/latency benchmark.
- **No independent third-party security penetration test** has been
  performed against this codebase as part of this delivery.
- See [19-known-limitations.md](19-known-limitations.md) for the
  complete, current limitations register.
