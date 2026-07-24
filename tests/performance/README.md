# Intelligent National Traffic Enforcement Platform — Performance / Load Testing

## What this is

`load_test.py` is a **real, runnable** load-test harness against the actual
application: real FastAPI app, real `TrafficProcessingService`, a real
on-disk SQLite `Database` (not mocked, not `:memory:`), driven over an
in-process ASGI transport (`Starlette TestClient`) with genuine
`ThreadPoolExecutor` concurrency. It covers a range of realistic traffic
shapes: normal load, burst, retry storms, duplicate storms (racing
concurrent writers on an identical natural key), out-of-order/delayed
timestamps, and deliberate connection-pool exhaustion.

Run it directly:
```
python -m tests.performance.load_test --all --requests 3000 --concurrency 100 \
    --groups 300 --group-size 8 --num-radars 50 --json-out report.json
```
A small smoke-scale version also runs as part of the normal test suite via
`tests/performance/test_load_smoke.py` (`pytest -m performance`).

## What it measures honestly (and what it doesn't)

Measures: throughput, p50/p95/p99/max latency, HTTP success/failure counts,
**actual DB row deltas** (not just HTTP status — the harness queries
`VehiclePass` row counts directly), and Prometheus `/metrics` counter deltas
scraped before/after each scenario.

Does NOT measure: real OS-level TCP/network overhead (in-process ASGI
transport, not a live socket), PostgreSQL at scale (see
`docs/product/15-testing-and-validation.md` for what has been validated
against a real PostgreSQL server), true multi-pod Kubernetes horizontal
scaling (no live cluster available), or a full national-scale run of
1,200 concurrent radars / 1,000,000 vehicles in a single execution
(every parameter is CLI-configurable specifically so this same script
can be re-run at that scale against real infrastructure — see below for
what was actually executed and measured at the scale exercised so far).

## Three real bugs this harness found — all three now FIXED

Running this harness against real concurrent HTTP traffic (not synthetic
unit tests) surfaced three genuine defects in `core/database.py`'s
SQLite-backed connection pool. Summary:

**1. FIXED — exception-class masking during best-effort rollback.**
`get_connection()`/`transaction()` attempt a defensive `ROLLBACK` on any
exception and previously only caught `sqlite3.OperationalError` when
swallowing an expected "no transaction is active" secondary failure. Under
real concurrency, CPython's sqlite3 module sometimes surfaces that exact
condition as the *base* `sqlite3.DatabaseError` class instead of the
`OperationalError` subclass — the narrow `except` didn't catch it, so the
secondary "cannot rollback"/"cannot commit" error escaped and **masked the
original exception** (e.g. a legitimate `DuplicateEntityException`) from
ever reaching the caller. Widened to `except sqlite3.Error` (the common base
for all sqlite3 exceptions) in the affected call sites in `database.py`.
Regression test: `tests/integration/core/test_database.py::
test_original_exception_survives_when_rollback_itself_fails`.

**2. FIXED (final closure pass) — unbounded write-transaction stampede.**
Root cause: nothing bounded how many threads could simultaneously reach
`BEGIN IMMEDIATE`. Under sustained high write concurrency (~60+ simultaneous
writers), dozens of threads raced SQLite's single-writer lock at once,
causing severe GIL/OS-scheduling stalls for whichever thread held the lock;
during that stall SQLite's own busy/locking machinery could close the
connection's transaction out from under it, so the eventual `COMMIT` failed
with "cannot commit - no transaction is active." Deep tracing proved
connection ownership and `_active_conn` ContextVar propagation were always
correct — this was purely a "too many simultaneous writers" problem. Fix:
`Database._writer_gate`, a bounded semaphore (`RADAR_DB_MAX_CONCURRENT_
WRITERS`, default 2) around the BEGIN-to-COMMIT/ROLLBACK window, plus
wrapping the specific "no transaction is active" pattern into a structured
`TransactionException` instead of letting it leak raw. Also widened
`retry_on_locked`'s except clause the same way — while explicitly excluding
`sqlite3.IntegrityError`, since constraint/trigger violations are legitimate
business outcomes that must never be silently retried or rewrapped (a real
regression caught by the existing test suite during this fix and corrected
immediately). Regression tests: `tests/concurrency/test_writer_gate.py`
(6 tests, including a sustained-concurrency stress test verified to fail
reliably with the gate disabled and pass reliably with it enabled).

**3. FIXED (final closure pass) — connection returned to the pool before its
cursor was consumed.** `Database.execute()` did `with self.get_connection()
as conn: return conn.execute(sql, params)` — the `with` block (and therefore
the connection's release back to the pool) completes as part of the
`return`, but the caller's `.fetchone()`/`.fetchall()` on the returned
cursor happens *after* that, on a separate line. Under high concurrency,
another thread could check out that same now-"free" connection and execute
a different statement before the original caller finished reading its
result set, corrupting the pending cursor — this is what produced the
`IndexError: tuple index out of range` (inside `sqlite3.Row` → `dict()`
conversion) and related `DatabaseError`/`TypeError` symptoms that dominated
the residual failure rate even after fix #2. Fix: `execute()` now fully
materializes the result set (`_MaterializedCursor`) *while the connection is
still held*, before it's released — the returned object has zero dependency
on any live connection state. Applied symmetrically to the PostgreSQL
adapter (same architectural flaw by code inspection; not independently load
tested, no live Postgres server available — see the closure report).

**Combined result, verified**: the exact same `--requests 3000
--concurrency 100` run that showed a 10-14% failure rate before these fixes
now shows **0 failures out of 3000/2400/2400/3000/3000/3000 requests across
all six scenarios**, reproduced across multiple runs, and holds clean even
at `--concurrency 200` (22,000 requests, 0 failures). See the closure report
for the full before/after evidence.

## Numbers actually measured in this pass

See the closure report for the full table (throughput/latency/error-rate per
scenario at `--requests 3000 --concurrency 100 --groups 300 --group-size 8`,
executed against a real on-disk SQLite database in this sandbox). Full
target-scale numbers (1,200 concurrent radars, 100K-1M vehicles, PostgreSQL
backend, multi-pod Kubernetes) require infrastructure not available here and
were not fabricated — re-run this exact script with larger `--requests`/
`--concurrency`/`--num-radars` against that infrastructure to obtain them.
