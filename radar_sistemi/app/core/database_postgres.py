"""
app/core/database_postgres.py — Phase 1 audit finding (see README
"Production migration": "SQLite -> PostgreSQL: `app/core/database.py` will
be the ONLY module that needs to change").

This module implements `Database`'s (see `core/database.py`) PUBLIC
interface (`get_connection`/`transaction`/`execute`/`close`) on top of
psycopg2 with the SAME SEMANTICS: connection pool, `BEGIN`/`COMMIT`/
`ROLLBACK`, contextvars-based "active transaction" detection (Unit of
Work) — see `database.py`'s module-level comment; the SAME design
decisions are REPEATED HERE, NOT REINVENTED.

**HONESTY STATEMENT (UPDATED — real Postgres integration validation
pass)**: this class was PREVIOUSLY validated ONLY by unit tests (a fake
pool), since the sandbox had no network-accessible Postgres server.
NOW `docker-compose.postgres.yml` (see repo root) provides a real,
dockerized PostgreSQL instance, and `tests/integration/core/
test_database_postgres_live.py` (activated when `RADAR_POSTGRES_TEST_DSN`
is provided, otherwise skipped) exercises this class against a REAL
server — see the UPDATED status in `docs/postgres-migration.md`.

**Parameter placeholders**: the repository layer (`app/repositories/*.py`)
uses SQLite's `?` syntax; psycopg2 expects `%s`. Rather than CHANGING this
in EVERY repository file (60+ methods, high-risk, wide surface), this
class translates the query passed to `execute()`/`transaction()` AT
EXECUTION TIME (`_translate_placeholders()`, using a simple tokenizer that
leaves `?` INSIDE quotes UNTOUCHED). Using the SAME single-seam approach,
`_maybe_append_returning_id()` (below) SOLVES the problem of `cur.lastrowid`
NEVER being populated in psycopg2 (see `_PgConnectionAdapter`'s own
comment) — with NO repository file CHANGED.

**RESOLVED (previously "required manual work")**: the 5 call sites using
`INSERT OR REPLACE` (`camera_repository.py`/`radar_repository.py`/
`route_repository.py`/`vehicle_pass_repository.py`/`whitelist_repository.py`)
have already been converted to the portable `INSERT ... ON CONFLICT (...)
DO UPDATE SET ...` syntax (works IDENTICALLY on BOTH SQLite >= 3.24 AND
PostgreSQL) — so there is NO NEED for any automatic/blind conversion in
this file.
"""
from __future__ import annotations

import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any, List, Optional

from ..exceptions import ConnectionPoolExhaustedException, TransactionException
from .database import _MaterializedCursor

if TYPE_CHECKING:
    # psycopg2 is imported LAZILY below (inside `PostgresDatabase.__init__`)
    # so that importing this module does not hard-require psycopg2 to be
    # installed (see that constructor's own comment) — this import only
    # ever runs for static type-checking (`TYPE_CHECKING` is always `False`
    # at runtime), so it preserves that lazy-dependency behavior exactly.
    from psycopg2.extras import RealDictRow

# Translates the `?` placeholder to `%s`, BUT does NOT touch `?`
# characters INSIDE single/double quotes (e.g. a literal "?" preserved in
# a text field).
_PLACEHOLDER_TOKEN_RE = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|\?")


def _translate_placeholders(sql: str) -> str:
    def _replace(match: "re.Match[str]") -> str:
        token = match.group(0)
        return "%s" if token == "?" else token
    return _PLACEHOLDER_TOKEN_RE.sub(_replace, sql)


# Real-Postgres integration validation pass: fixes the "KNOWN REMAINING
# GAP" documented on `_PgConnectionAdapter` below and in
# `docs/postgres-migration.md` §1.1 — psycopg2 never populates
# `cursor.lastrowid` (PostgreSQL has no such concept; the idiomatic
# equivalent is `INSERT ... RETURNING id`). Rather than rewriting the ~25
# repository call sites that read `cur.lastrowid` after an `INSERT` (wide,
# individually-risky — the exact reason this was previously left undone),
# this transparently appends `RETURNING id` to plain INSERTs at the SAME
# single seam `_translate_placeholders()` already uses, and reports the
# returned value back to callers as `.lastrowid` — matching the SQLite
# adapter's public contract exactly, with zero repository changes.
#
# `_TABLES_WITHOUT_SERIAL_ID_PK`: tables whose primary key is a natural
# key, not a `BIGSERIAL`/`SERIAL` "id" column — `RETURNING id` would fail
# with "column id does not exist" for these. Verified against
# `schema_postgres.sql` (kept in sync the same way
# `docs/postgres-migration.md` §3.1 manually tracks the `INSERT OR
# REPLACE` call sites — both are small, explicit, reviewed lists rather
# than an auto-detected one, matching this codebase's existing
# `_JUSTIFIED_EXEMPTIONS` style, see
# `tests/security/test_authorization_coverage.py`).
_TABLES_WITHOUT_SERIAL_ID_PK = frozenset({
    "radar", "whitelist", "admin", "pendingcrossingcache", "role",
    "permission", "rolepermission", "systemsettings", "session", "camera",
    "apiclient", "incidentcorrelation",
})

_INSERT_TABLE_RE = re.compile(r"(?is)^\s*INSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_]*)")
_HAS_RETURNING_RE = re.compile(r"(?is)\bRETURNING\b")


def _maybe_append_returning_id(sql: str) -> str:
    """Appends `RETURNING id` only to plain `INSERT INTO ...` statements
    (that do NOT already HAVE their own `RETURNING`) on tables with an
    `id` (BIGSERIAL/SERIAL) column. `UPDATE`/`DELETE`/`SELECT` AND
    statements that already carry a `RETURNING` are left UNTOUCHED."""
    match = _INSERT_TABLE_RE.match(sql)
    if not match or _HAS_RETURNING_RE.search(sql):
        return sql
    table = match.group(1).lower()
    if table in _TABLES_WITHOUT_SERIAL_ID_PK:
        return sql
    return f"{sql.rstrip().rstrip(';')} RETURNING id"


def _reraise_as_sqlite_integrity_error_if_applicable(exc: Exception) -> None:
    """Real-Postgres integration validation pass — CRITICAL correctness
    gap found by live testing (a real `UNIQUE` violation went
    unhandled): repository code across this codebase (e.g.
    `vehicle_pass_repository.py: insert_pass()`, the `VehiclePass`
    idempotency/dedup guard that makes duplicate radar transmissions a
    safe no-op instead of a second violation) catches `sqlite3.
    IntegrityError` SPECIFICALLY to convert constraint violations into
    domain exceptions (`DuplicateEntityException`). `psycopg2`'s own
    `IntegrityError` is a COMPLETELY UNRELATED class from a different
    driver — that `except sqlite3.IntegrityError` clause would never
    catch it, so this idempotency guarantee was SILENTLY BROKEN for the
    Postgres backend (confirmed live: a duplicate-`VehiclePass` write
    raised an unhandled `psycopg2.errors.UniqueViolation` instead of
    being caught and converted).

    Re-raising as an actual `sqlite3.IntegrityError` (a plain, driver-
    independent Python exception class — constructing one needs no live
    SQLite connection) lets EVERY existing repository `except sqlite3.
    IntegrityError` call site keep working, UNCHANGED, for BOTH
    backends — the same "single seam, zero repository changes"
    philosophy as `_translate_placeholders()`/`_maybe_append_returning_id()`.

    Only `psycopg2.IntegrityError` (and its subclasses — UniqueViolation/
    ForeignKeyViolation/CheckViolation/NotNullViolation, AND the
    AuditLog-immutability trigger's `RAISE EXCEPTION`, which
    `generate_postgres_schema.py` now raises with SQLSTATE class `23`
    specifically so it lands here too — bax `_TRIGGER_REPLACEMENT`)
    are re-raised this way; every other Postgres error keeps its
    original type (callers should not receive a misleading
    "IntegrityError" for e.g. a connectivity failure)."""
    import psycopg2

    if isinstance(exc, psycopg2.IntegrityError):
        raise sqlite3.IntegrityError(str(exc)) from exc


class _PgConnectionAdapter:
    """Staging-readiness pass — CRITICAL parity gap found by code
    inspection (no real Postgres server available to catch this via live
    testing): raw `psycopg2` connections have NO `.execute()` convenience
    method, unlike `sqlite3.Connection`. Every repository method across
    this codebase that receives a `conn` parameter directly (the majority
    of write operations — the whole Unit-of-Work pattern passes `conn`
    through nested calls) calls `conn.execute(sql, params)` uniformly for
    both backends. Before this fix, `PostgresDatabase.get_connection()`/
    `transaction()` yielded the RAW psycopg2 connection — any repository
    method receiving it would have crashed immediately with
    `AttributeError: 'connection' object has no attribute 'execute'` the
    first time `db_backend=postgres` was used for any real write flow
    (e.g. `TrafficProcessingService.process_pass()`). The previous fake-pool
    unit tests never caught this because the fake's `_FakeConnection` was
    modeled with a sqlite3-shaped `.execute()` method, not real psycopg2's
    actual shape — exactly the kind of gap "unit-tested with a fake, never
    verified against real infrastructure" exists to warn about.

    This thin wrapper adds `.execute()` (opening a fresh cursor per call,
    mirroring `sqlite3.Connection.execute()`'s own semantics) while
    transparently delegating everything else (`.commit()`, `.rollback()`,
    `.cursor()`) to the real connection via `__getattr__` — no other code
    in this file or any repository needed to change.

    FORMERLY a known remaining gap, FIXED in the real-Postgres integration
    validation pass: the cursor returned by `.execute()` used to always
    report `.lastrowid` as `None` — psycopg2 only populates `.lastrowid`
    via legacy row-OID support, which PostgreSQL disables by default and
    which this schema's `BIGSERIAL PRIMARY KEY` columns do not use. Rather
    than rewriting the ~25 affected repository call sites individually
    (the reason this was previously left undone — a wide, individually-
    risky change), `_maybe_append_returning_id()` (module-level, above)
    transparently appends `RETURNING id` to plain `INSERT`s at this same
    single seam, and `execute()` below reports the returned value back as
    `.lastrowid` — so `cur.lastrowid` now behaves like SQLite's for every
    `id`-keyed table, with no repository changes. Natural-key tables
    (`_TABLES_WITHOUT_SERIAL_ID_PK`) are excluded; nothing reads
    `.lastrowid` after inserting into those (they have no surrogate id)."""

    def __init__(self, conn, translate):
        self._conn = conn
        self._translate = translate

    def execute(self, sql, params=()):
        translated = self._translate(sql)
        with_returning = _maybe_append_returning_id(translated)
        cur = self._conn.cursor()
        try:
            cur.execute(with_returning, params)
        except Exception as exc:
            _reraise_as_sqlite_integrity_error_if_applicable(exc)
            raise
        if with_returning != translated:
            # `RETURNING id` was appended — the result must be presented
            # in the SAME shape as SQLite's `.lastrowid` semantics. NOTE:
            # on real psycopg2 cursors `.lastrowid` is a READ-ONLY
            # property — `cur.lastrowid = ...` CRASHES on a real cursor
            # with `AttributeError: readonly attribute` (this was a bug
            # discoverable ONLY against real Postgres, one the fake-pool
            # tests could NEVER catch — the fake test cursor allowed free
            # attribute assignment, real psycopg2 does NOT). So INSTEAD OF
            # modifying the raw cursor, `_PgCursorWithLastrowidOverride`
            # (below) — following the SAME "thin wrapper + delegate
            # everything via __getattr__" pattern as `_PgConnectionAdapter`
            # ITSELF — a wrapper OBJECT is returned.
            row = cur.fetchone()
            lastrowid = row["id"] if row is not None else None
            return _PgCursorWithLastrowidOverride(cur, lastrowid)
        return cur

    def __getattr__(self, name):
        return getattr(self._conn, name)


class _PgCursorWithLastrowidOverride:
    """A thin wrapper that overrides the real psycopg2 cursor's
    `.lastrowid` (ALWAYS `None`, READ-ONLY) — see the comment on
    `_PgConnectionAdapter.execute()`. Everything else (`.fetchone()`/
    `.fetchall()`/`.rowcount`/`.description` etc.) is transparently
    delegated to the raw cursor via `__getattr__`; ONLY `.lastrowid`
    returns this class's OWN value, extracted from RETURNING."""

    def __init__(self, cursor, lastrowid):
        self._cursor = cursor
        self.lastrowid = lastrowid

    def __getattr__(self, name):
        return getattr(self._cursor, name)


class PostgresDatabase:
    """The SAME public interface as `core/database.py: Database`. At the
    composition root it is enough to choose THIS class INSTEAD OF SQLite
    (see "Integration point" in `docs/postgres-migration.md`)."""

    def __init__(self, dsn: str, pool_size: int = 10, connect_timeout: float = 10.0):
        import psycopg2
        import psycopg2.extras
        import psycopg2.pool

        self._psycopg2 = psycopg2
        self.dsn = dsn
        self._pool = psycopg2.pool.ThreadedConnectionPool(
            # Real-Postgres integration validation pass: libpq's
            # `connect_timeout` connection parameter MUST be a whole
            # number of seconds — passing the float default (`10.0`)
            # unchanged fails immediately with `psycopg2.OperationalError:
            # invalid integer value "10.0" for connection option
            # "connect_timeout"`. The fake-pool unit tests never caught
            # this because they never invoke real psycopg2 connection
            # logic. `int(...)` (not `round`) matches this constructor's
            # own default (`10.0` -> `10`) and every realistic caller's
            # intent (a whole-second timeout).
            1, pool_size, dsn=dsn, connect_timeout=int(connect_timeout),
            cursor_factory=psycopg2.extras.RealDictCursor,
        )
        self._active_conn: ContextVar[Optional[Any]] = ContextVar(
            f"radar_pg_active_conn_{id(self)}", default=None
        )
        self._savepoint_depth: ContextVar[int] = ContextVar(
            f"radar_pg_savepoint_depth_{id(self)}", default=0
        )
        self._lock = threading.Lock()

    def _get_pooled_connection(self, timeout: float):
        """An asymmetry discovered LIVE during real Docker Compose
        concurrency validation: psycopg2's `ThreadedConnectionPool.
        getconn()` has NO waiting/blocking built into it AT ALL — unlike
        the SQLite-side pool (`core/database.py: Database.get_connection()`
        — a real `queue.Queue.get(timeout=...)`, which TRULY waits for a
        free connection), it IMMEDIATELY raises `PoolError` the moment
        every connection is in use — even if a connection will free up
        one millisecond later. A load that exceeds `pool_size` by even a
        LITTLE would queue up and complete successfully on SQLite, BUT
        would fail IMMEDIATELY on Postgres — a real load test proved this
        live. This bounded retry-with-backoff loop restores the SAME
        "wait up to `timeout` seconds" semantics for both backends."""
        deadline = time.monotonic() + timeout
        backoff = 0.01
        while True:
            try:
                return self._pool.getconn()
            except self._psycopg2.pool.PoolError as exc:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ConnectionPoolExhaustedException(
                        f"{timeout}s ərzində Postgres connection pool-dan boş bağlantı tapılmadı: {exc}"
                    ) from exc
                time.sleep(min(backoff, remaining))
                backoff = min(backoff * 2, 0.25)

    @contextmanager
    def get_connection(self, timeout: float = 10.0):
        active = self._active_conn.get()
        if active is not None:
            yield active
            return

        conn = self._get_pooled_connection(timeout)

        # See the module-level `_PgConnectionAdapter` comment: the WRAPPED
        # object is ALWAYS what is stored in `_active_conn` (AND therefore
        # what is YIELDED everywhere), so that repository code can call
        # `conn.execute(...)` the SAME way for BOTH backends.
        wrapped = _PgConnectionAdapter(conn, _translate_placeholders)
        token = self._active_conn.set(wrapped)
        try:
            yield wrapped
        except Exception:
            conn.rollback()
            raise
        finally:
            self._active_conn.reset(token)
            self._pool.putconn(conn)

    @contextmanager
    def transaction(self, timeout: float = 10.0):
        """The SAME semantics as `Database.transaction()` (SQLite),
        INCLUDING nested SAVEPOINT support (production-hardening pass,
        Phase 6) — if the inner block raises an exception, ONLY ITS
        writes are rolled back via ROLLBACK TO SAVEPOINT, the outer
        transaction remains untouched."""
        already_active = self._active_conn.get()
        if already_active is not None:
            depth = self._savepoint_depth.get() + 1
            depth_token = self._savepoint_depth.set(depth)
            sp_name = f"radar_sp_{depth}"
            cur = already_active.cursor()
            cur.execute(f"SAVEPOINT {sp_name}", ())
            try:
                yield already_active
                cur.execute(f"RELEASE SAVEPOINT {sp_name}", ())
            except Exception:
                cur.execute(f"ROLLBACK TO SAVEPOINT {sp_name}", ())
                cur.execute(f"RELEASE SAVEPOINT {sp_name}", ())
                raise
            finally:
                self._savepoint_depth.reset(depth_token)
            return

        with self.get_connection(timeout=timeout) as conn:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def execute(self, sql: str, params: tuple = ()) -> "_MaterializedCursor[RealDictRow]":
        """A single-statement, autocommit query — the SAME semantics as
        `Database.execute()`. If we are ALREADY inside an active
        `transaction()` block (see `already_in_transaction`), NO commit
        is DONE HERE — the outer `transaction()` block will commit ONCE
        when it finishes (Unit of Work, the SAME as `database.py`'s
        module comment).

        Final closure pass: a SYMMETRIC fix for the SAME
        cursor-read-after-connection-release bug found in
        `core/database.py: Database.execute()` (see that method's
        detailed comment) — the result rows are FULLY read WHILE the
        connection is STILL HELD inside `self.get_connection()`.
        HONESTY NOTE: this fix was applied for code-level SYMMETRY — it
        has NOT been SEPARATELY CONFIRMED via a load test against a real
        PostgreSQL server (see docs/postgres-migration.md)."""
        translated = _translate_placeholders(sql)
        # See the same explanation in `_PgConnectionAdapter.execute()`:
        # `RETURNING id` is transparently appended so that `cur.lastrowid`
        # behaves the SAME as SQLite's. This method calls `conn.cursor()`
        # DIRECTLY (NOT `_PgConnectionAdapter.execute()`), so the SAME
        # logic is applied SEPARATELY HERE.
        translated_with_returning = _maybe_append_returning_id(translated)
        already_in_transaction = self._active_conn.get() is not None
        with self.get_connection() as conn:
            cur = conn.cursor()
            try:
                cur.execute(translated_with_returning, params)
                fetched: List["RealDictRow"] = cur.fetchall() if cur.description is not None else []
            except self._psycopg2.Error as exc:
                conn.rollback()
                _reraise_as_sqlite_integrity_error_if_applicable(exc)
                raise TransactionException(f"Postgres sorğusu uğursuz oldu: {exc}") from exc
            if not already_in_transaction:
                conn.commit()
            if translated_with_returning != translated and fetched:
                # The synthetic result of RETURNING id — converted into
                # `lastrowid`, NOT into `rows` (so it stays consistent
                # with SQLite's "empty result after INSERT" appearance).
                lastrowid = fetched[0]["id"]
                rows: List["RealDictRow"] = []
            else:
                lastrowid = cur.lastrowid if hasattr(cur, "lastrowid") else None
                rows = fetched
            return _MaterializedCursor(rows, lastrowid, cur.rowcount)

    def close(self) -> None:
        self._pool.closeall()
