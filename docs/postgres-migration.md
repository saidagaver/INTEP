# Intelligent National Traffic Enforcement Platform — PostgreSQL Migration Guide

**Status: validated.** The PostgreSQL backend has been run against a
real, containerized PostgreSQL 16.14 server via
`docker-compose.postgres.yml`, with 9/9 non-mocked integration tests
passing (run twice to confirm determinism) — see
[`docs/product/15-testing-and-validation.md`](product/15-testing-and-validation.md)
for the exact commands and results. This document previously stated that
the backend was "unverified against a real server" — that was accurate
at an earlier point in this platform's engineering history and is not
accurate of the current codebase. It has been rewritten to describe the
validated state, including the real defects that live validation found
and fixed (several of which no fake-driver unit test could have caught).

**Scope:** everything needed to run the Platform against PostgreSQL instead
of SQLite — schema, connection/transaction layer, and the SQLite-specific
SQL constructs that needed a portable rewrite.

---

## 1. Defects Found and Fixed by Real-Server Validation

The following defects were found specifically because this backend was
run against a real PostgreSQL server rather than only a fake-driver unit
test double. Each is fixed in the current codebase and covered by a
regression test.

### 1.1 Raw psycopg2 connection missing `.execute()`

`PostgresDatabase.get_connection()`/`transaction()` originally yielded
the **raw** `psycopg2` connection object. Unlike `sqlite3.Connection`, a
raw psycopg2 connection has no `.execute()` method, only `.cursor()`.
Every repository method that receives `conn` as a parameter calls
`conn.execute(sql, params)` directly (the Unit-of-Work pattern passes
`conn` through nested calls). This was never caught by the original
fake-pool unit tests because the fake connection double was modeled with
a sqlite3-shaped `.execute()` method, not psycopg2's actual shape.

**Fixed:** `_PgConnectionAdapter` (`app/core/database_postgres.py`)
wraps the raw connection, adding `.execute()` (opens a fresh cursor per
call, mirroring `sqlite3.Connection.execute()`'s semantics) while
delegating everything else transparently via `__getattr__`.

### 1.2 `cursor.lastrowid` always `None` on PostgreSQL

psycopg2 only populates `.lastrowid` via legacy row-OID support, which
PostgreSQL disables by default and which this schema's
`BIGSERIAL PRIMARY KEY` columns do not use. Roughly 25 repository call
sites rely on `cur.lastrowid` after an `INSERT` to get the new row's ID
(e.g. `RoadRepository.add_road()`, most `create()`/`register()`
methods) — each would have silently received `None` instead of a real
ID against PostgreSQL.

**Fixed:** `_maybe_append_returning_id()` transparently appends
`RETURNING id` to plain `INSERT INTO ...` statements (on tables with an
`id` primary key, and only when the statement doesn't already carry its
own `RETURNING`), and the result is surfaced back to callers as
`.lastrowid` — matching SQLite's semantics without touching the ~25
call sites. See `app/core/database_postgres.py` for the exact
implementation and its scoping rules.

### 1.3 Schema-generation foreign-key ordering

Two foreign keys referenced tables that had not yet been created at the
point PostgreSQL evaluates constraints — SQLite is lenient about forward
references at `CREATE TABLE` time; PostgreSQL is not. Fixed in
`scripts/generate_postgres_schema.py`'s table-ordering logic.

### 1.4 Connection-timeout type mismatch

`psycopg2` requires a whole number of seconds for `connect_timeout`; the
default was a float. Fixed.

### 1.5 Missing driver dependency and schema file in the container image

The `psycopg2` driver dependency and `schema_postgres.sql` were not
included in the built container image, so the PostgreSQL backend could
never have started in that container even with a reachable PostgreSQL
server. Fixed in `Dockerfile`.

### 1.6 Container filesystem-permission defect

Fixed — see `Dockerfile`.

### 1.7 Startup race condition on first bootstrap

The API and worker processes could both attempt schema bootstrap
concurrently against an empty database. Fixed with a PostgreSQL advisory
lock (`pg_advisory_lock`/`pg_advisory_unlock`) serializing
`bootstrap_if_empty()` across processes.

### 1.8 Cross-backend exception-handling gap breaking idempotency

PostgreSQL constraint-violation exceptions were not recognized by
repository-layer code written against SQLite's exception type, silently
breaking the duplicate-event idempotency guarantee specifically on the
PostgreSQL backend. Fixed by mapping the PostgreSQL exception hierarchy
(`IntegrityError` vs. `InternalError`/`RaiseException`) to the same
application-level exception SQLite raises, and re-verified end-to-end.

## 2. What Exists Today — Implemented, Validated

| Component | File | Status |
|---|---|---|
| `PostgresDatabase` (same public interface as `Database`: `get_connection`/`transaction`/`execute`/`close`, including real SAVEPOINT-based nested transactions) | `app/core/database_postgres.py` | Implemented, validated against a real PostgreSQL 16.14 server |
| `bootstrap_if_empty()` — one-shot schema bootstrap (applies `schema_postgres.sql` only if the target database has zero tables; not an incremental migration runner) | `app/core/migrator_postgres.py` | Implemented, validated, advisory-lock-serialized against concurrent bootstrap attempts |
| `?` → `%s` placeholder translation (quote-aware) | `app/core/database_postgres.py: _translate_placeholders()` | Implemented, validated |
| PostgreSQL-flavored schema (56 tables) | `schema_postgres.sql` (generated by `scripts/generate_postgres_schema.py`) | Generated from `schema.sql`, applied and validated against a real server |
| Trigger translation (`AuditLog` immutability) | `schema_postgres.sql` (hand-written plpgsql) | Validated against a real server |
| `RETURNING id` / `.lastrowid` compatibility shim | `app/core/database_postgres.py` | Implemented, validated |

See [`docs/product/15-testing-and-validation.md`](product/15-testing-and-validation.md)
for exactly what was exercised (schema bootstrap, CRUD, transaction
commit/rollback, nested SAVEPOINT rollback, 20 concurrent writer
threads, advisory-lock bootstrap serialization, and end-to-end duplicate-
event idempotency) and the exact commands to reproduce these results.

---

## 3. Why the Schema Translation Is Small

The `Database`/repository split in this codebase (`app/core/database.py`,
`app/repositories/*.py`) isolates almost all SQLite-specific behavior
behind one seam. Concretely:

- Every table column type used (`TEXT`, `REAL`, `INTEGER`, `CHECK`,
  `FOREIGN KEY ... ON DELETE/ON UPDATE`) is valid PostgreSQL syntax
  as-is — no translation needed.
- Table/column names are intentionally left unquoted in
  `schema_postgres.sql` (see the generator script's own comment).
  PostgreSQL folds unquoted identifiers to lowercase
  (`VehiclePass` → `vehiclepass`) — since the entire repository layer
  also writes unquoted CamelCase identifiers in its raw SQL
  (`SELECT * FROM VehiclePass`), both the DDL and every query fold to
  the same lowercase name and match correctly.
- The remaining syntax gaps are `INTEGER PRIMARY KEY AUTOINCREMENT` →
  `BIGSERIAL PRIMARY KEY`, and SQLite's
  `CREATE TRIGGER ... BEGIN ... RAISE(ABORT, ...) END` → PostgreSQL
  plpgsql functions + `CREATE TRIGGER ... EXECUTE FUNCTION ...`. Both
  are handled by `scripts/generate_postgres_schema.py`.

## 4. SQLite-Specific SQL Constructs — Rewritten to Portable SQL

SQLite's `INSERT OR REPLACE` deletes the conflicting row and re-inserts
a new one, resetting the row's primary key and triggering
`ON DELETE CASCADE` on any child rows referencing the old row.
PostgreSQL's `INSERT ... ON CONFLICT (...) DO UPDATE SET ...` instead
updates the row in place — the primary key survives and no
`ON DELETE CASCADE` fires. These are different semantics, not just
different syntax, so this could not be a blind find-and-replace.

All call sites previously using `INSERT OR REPLACE`/`INSERT OR IGNORE`
have been rewritten to `ON CONFLICT ... DO UPDATE SET ...` /
`ON CONFLICT ... DO NOTHING`, verified individually against `schema.sql`
for `ON DELETE CASCADE` implications, and validated against a real
PostgreSQL server:

| File | Table | Conflict target |
|---|---|---|
| `app/repositories/camera_repository.py` | `Camera` | `camera_code` |
| `app/repositories/radar_repository.py` | `Radar` | `radar_code` |
| `app/repositories/route_repository.py` | `RouteCache` | (route pair) |
| `app/repositories/vehicle_pass_repository.py` | `PendingCrossingCache` | `plate` |
| `app/repositories/whitelist_repository.py` | `Whitelist` | `plate` |

### Placeholder translation is a runtime shim, not a schema change

`PostgresDatabase._translate_placeholders()` rewrites `?` → `%s` at
query-execution time so the repository files don't need `%s` written
natively everywhere. This is a pragmatic, validated bridge; a future
iteration could rewrite repositories to use `%s` natively and drop the
translation shim, but there is no correctness reason to do so now.

---

## 5. Integration Point (Where This Plugs Into the Running Application)

`app/composition_root.py: build_container()` branches on
`settings.db_backend`:

```python
if settings.db_backend == "postgres":
    from .core.database_postgres import PostgresDatabase
    from .core.migrator_postgres import bootstrap_if_empty
    db = PostgresDatabase(dsn=settings.postgres_dsn, pool_size=settings.db_pool_size)
    bootstrap_if_empty(db, schema_sql_path=base_dir / "schema_postgres.sql")
else:
    db = Database(settings)
    apply_pending_migrations(db, migrations_dir)
```

`Settings` carries `db_backend` (`"sqlite"` default, `"postgres"`
opt-in), `postgres_dsn`, and `postgres_statement_timeout_ms` — all
env-var driven (`RADAR_DB_BACKEND`, `RADAR_POSTGRES_DSN`,
`RADAR_POSTGRES_STATEMENT_TIMEOUT_MS`). Setting
`RADAR_DB_BACKEND=postgres` without `RADAR_POSTGRES_DSN` fails fast with
a `RuntimeError` at settings-build time (the same fail-fast philosophy
as `RADAR_ENV`) rather than falling back to SQLite silently.

`bootstrap_if_empty()` is intentionally **not** an incremental migration
runner — it applies the full `schema_postgres.sql` snapshot exactly
once, only when the target database is empty (zero tables), and is
advisory-lock-serialized against concurrent bootstrap attempts from
multiple processes. If a new migration is added to `migrations/`,
`schema_postgres.sql` must be regenerated (§6) and re-applied manually
(or the target database dropped and re-bootstrapped) — there is not yet
a real incremental Postgres migration runner. This is a documented,
current limitation — see
[`docs/product/19-known-limitations.md`](product/19-known-limitations.md).

## 6. Running the Real Validation Locally

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up -d postgres
RADAR_POSTGRES_TEST_DSN=postgresql://radar:radar_dev_password_change_me@localhost:5432/radar \
    pytest tests/integration/core/test_database_postgres_live.py -v
```

See [`docs/product/15-testing-and-validation.md`](product/15-testing-and-validation.md)
for the full result and what each test exercises.

## 7. Remaining Work

1. **Dedicated PostgreSQL load/throughput testing.** Concurrency
   *correctness* has been validated (20 concurrent writer threads, zero
   errors); a dedicated throughput/latency load-testing pass (the kind
   already performed against the SQLite backend via
   `tests/performance/load_test.py`) has not yet been run against
   PostgreSQL.
2. **A real incremental migration runner for PostgreSQL** (see §5) —
   `bootstrap_if_empty()` handles first-time bootstrap only.

## 8. Regenerating `schema_postgres.sql`

```bash
python3 scripts/generate_postgres_schema.py
```

Run this whenever `schema.sql` changes (i.e. whenever a new
`migrations/000N_*.sql` file is added and
`scripts/regenerate_schema_sql.py` has been re-run) — the same
"keep the reference snapshot in sync" discipline enforced for
`schema.sql` itself.
