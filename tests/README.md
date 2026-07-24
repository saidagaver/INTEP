# Intelligent National Traffic Enforcement Platform — Test suite structure

The test suite is organized into six purpose-named directories:

| Directory | What lives here |
|---|---|
| `unit/` | Pure logic, no DB/IO: validators, settings/config parsing. |
| `integration/` | Multiple real layers collaborating (service → repository → real SQLite `Database`, via the `container` fixture in `tests/conftest.py`). Subfolders by domain: `core/` (Database/QueryBuilder/object storage/composition root), `database/` (schema↔migrations sync guard), `repositories/`, `services/`, `national_platform/`, `workers/`, `scripts/` (operational scripts like backup/restore). |
| `security/` | Auth, RBAC/authorization coverage, KMS/signing-key adapter, security-hardening regression tests. |
| `concurrency/` | Anything requiring real threads/locks to prove correctness: DB connection-pool locking/deadlock-avoidance, background worker queue concurrency and crash-recovery durability. |
| `performance/` | The Phase-13 load-test harness (`load_test.py`, real app + real SQLite + real HTTP surface, 6 traffic-shape scenarios) plus a small always-run smoke test. See `tests/performance/README.md` for full detail, including two real concurrency bugs the harness found (one fixed, one still open — HIGH SEVERITY, see the final report). |
| `e2e/` | Full HTTP API surface via FastAPI `TestClient` (auth, RBAC-gated endpoints, rate limiting, health probes, `/metrics`). |

Shared fixtures (`container`, `admin_container` — a fresh isolated
`:memory:` SQLite database per test) live in `tests/conftest.py` at the
root and apply to every subdirectory automatically; `tests/e2e/conftest.py`
adds the HTTP-specific fixtures (`client`, bearer tokens, low-rate-limit
client) used only by the `e2e/` tests.

Run everything:
```
pytest tests/
```
Exclude the (still fast, ~5s) performance smoke tests:
```
pytest tests/ -m "not performance"
```
Run the full, configurable load-test harness manually (not part of the
default suite — see `tests/performance/README.md`):
```
python -m tests.performance.load_test --all --requests 3000 --concurrency 100
```
