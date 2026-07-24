"""
app/core/database.py — v5 (Phase 2 §2): full rewrite of db.py.

PREVIOUS STATE (`radar_sistemi/db.py`): a single global connection, manual
`conn.commit()`/`maybe_commit()` calls, NO retry when locked.

NEW SYSTEM:
  - **Connection Pool**: a simple `queue.Queue`-based pool (sufficient for
    SQLite — NOT a server-side connection pool, but REUSE of in-process
    connections). For `:memory:` databases the pool is MEANINGLESS (each
    connection is a SEPARATE database) — in that case a SINGLE, shared
    connection is kept (for use in tests).
  - **Transaction Manager**: `with db.transaction() as conn:` — BEGIN
    IMMEDIATE is opened automatically, COMMIT if the block succeeds,
    ROLLBACK on EXCEPTION. The caller no longer EVER commits/rolls back
    manually.
  - **Retry Mechanism**: `@retry_on_locked` — retries with exponential-like
    backoff when a "database is locked" error is encountered.
  - **Query Builder**: `QueryBuilder` — builds dynamic SQL that is ALWAYS
    `?`-parameterized (prepared statement); values are NEVER inserted via
    string concatenation — SQL injection risk is structurally eliminated.

PostgreSQL migration note: this module will be the ONLY place that needs
to change (see README "Production migration") — the `Database` interface
(get_connection/transaction/execute) stays the same, the internal
implementation switches to `psycopg2.pool`.
"""
import queue
import sqlite3
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import Any, Generic, Iterable, Iterator, List, Optional, Tuple, TypeVar

from ..config.settings import Settings, get_settings
from ..exceptions import ConnectionPoolExhaustedException, TransactionException
from .metrics import db_pool_exhausted_total

# Phase 2G FIX (Phase 1 audit §2 finding): in the PREVIOUS version this was
# a MODULE-level `ContextVar` (SHARED ACROSS all `Database` instances). This
# created a live, demonstrated bug: if TWO SEPARATE `Database` instances'
# `transaction()` calls were NESTED within the same thread/context (e.g.
# `with db_a.transaction(): with db_b.transaction():`), `db_b.transaction()`
# — seeing that `_active_conn.get()` returned `db_a`'s connection (NOT
# None) — would MISTAKENLY REUSE `db_a`'s connection instead of opening ITS
# OWN new transaction. As a result, writes intended for `db_b` would
# SILENTLY land in `db_a`.
#
# FIX: `_active_conn` is now created as EACH `Database` instance's OWN,
# INDEPENDENT `ContextVar` (see `Database.__init__`) — no "active
# transaction" state is SHARED between instances.


def _connect(db_path: str, busy_timeout_ms: int) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
    conn.execute("PRAGMA journal_mode = WAL" if db_path != ":memory:" else "PRAGMA journal_mode = MEMORY")
    return conn


def retry_on_locked(attempts: Optional[int] = None, backoff_seconds: Optional[float] = None):
    """Decorator that retries on a "database is locked" error.
    If `attempts`/`backoff_seconds` are not given, they are read from `Settings`.

    Final closure pass: two fixes were made. (1) `settings = get_settings()`
    PREVIOUSLY took `functools.lru_cache`'s OWN internal lock on EVERY SINGLE
    call — this decorator is applied to `Database.execute()`, meaning it is
    called THOUSANDS of times under HIGH concurrency, each time needlessly
    ACQUIRING-AND-RELEASING a SHARED lock (a contributor to the measured
    concurrency bug, see the `_writer_gate` comment in `Database.__init__`).
    `self` (`args[0]`, this decorator is applied ONLY to `Database` methods)
    already carries its OWN, immutable `self.settings` — a REPEATED
    `get_settings()` call is NOT needed. (2) `except sqlite3.OperationalError`
    was too narrow (see the SAME class-of-risk in `get_connection()`/
    `transaction()`) — now `sqlite3.Error` (the PARENT class of all sqlite3
    exceptions) is caught, BUT (this widening was a REGRESSION — FOUND AND
    FIXED via a real test) `sqlite3.IntegrityError` is DELIBERATELY excluded:
    this is the class of UNIQUE/CHECK/trigger (e.g. AuditLog immutability)
    VIOLATIONS — these are REAL, EXPECTED business-level outcomes, NOT a
    "locked database", and the caller (e.g. a repository's own
    `except sqlite3.IntegrityError` catch, to convert it into
    `DuplicateEntityException`) must see them RAW, UNMODIFIED — they must
    NOT be WRAPPED into a `TransactionException`."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            settings = args[0].settings if args else get_settings()
            max_attempts = attempts if attempts is not None else settings.db_retry_attempts
            backoff = backoff_seconds if backoff_seconds is not None else settings.db_retry_backoff_seconds
            last_exc = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except sqlite3.IntegrityError:
                    raise  # CONSTRAINT/immutability violation — NEVER swallowed/retried
                except sqlite3.Error as exc:
                    if "locked" not in str(exc).lower() or attempt == max_attempts:
                        last_exc = exc
                        break
                    time.sleep(backoff * attempt)
                    last_exc = exc
            raise TransactionException(
                f"Verilənlər bazası kilidli qaldı ({max_attempts} cəhddən sonra): {last_exc}"
            )
        return wrapper
    return decorator


class QueryBuilder:
    """Dynamic, prepared-statement SQL builder. NEVER writes a value
    directly into the string — all values are passed as `?` parameters."""

    def __init__(self, table: str):
        self.table = table
        self._select_cols = "*"
        self._wheres: List[str] = []
        self._params: List[Any] = []
        self._order_by: Optional[str] = None
        self._limit: Optional[int] = None

    def select(self, *columns: str) -> "QueryBuilder":
        self._select_cols = ", ".join(columns) if columns else "*"
        return self

    def where(self, condition: str, *params: Any) -> "QueryBuilder":
        """`condition`: an expression with `?` placeholders, e.g. `where("plate = ?", plate)`."""
        self._wheres.append(condition)
        self._params.extend(params)
        return self

    def where_in(self, column: str, values: Iterable[Any]) -> "QueryBuilder":
        values = list(values)
        if not values:
            self._wheres.append("1 = 0")   # empty IN() -> nothing should match
            return self
        placeholders = ", ".join("?" for _ in values)
        self._wheres.append(f"{column} IN ({placeholders})")
        self._params.extend(values)
        return self

    def order_by(self, clause: str) -> "QueryBuilder":
        self._order_by = clause
        return self

    def limit(self, n: int) -> "QueryBuilder":
        self._limit = n
        return self

    def build(self) -> Tuple[str, tuple]:
        sql = f"SELECT {self._select_cols} FROM {self.table}"
        if self._wheres:
            sql += " WHERE " + " AND ".join(self._wheres)
        if self._order_by:
            sql += f" ORDER BY {self._order_by}"
        if self._limit is not None:
            sql += f" LIMIT {int(self._limit)}"
        return sql, tuple(self._params)


# Type-safety hardening pass: `_MaterializedCursor` is shared between this
# SQLite backend (rows are real `sqlite3.Row`) and `database_postgres.py`'s
# `PostgresDatabase` (rows are psycopg2 `RealDictRow`, a dict subclass —
# see `database_postgres.py`'s `cursor_factory=RealDictCursor`) — it is
# genuinely generic over the row shape, not SQLite-specific, so it is
# declared `Generic[RowT]` rather than hardcoded to `sqlite3.Row` (which
# would silently mis-describe every Postgres row as a `sqlite3.Row`, as
# happened transiently while landing this pass — see
# `core/migrator_postgres.py`'s `_has_any_table()`, the one real call site
# that inspects a row's shape directly).
RowT = TypeVar("RowT")


class _MaterializedCursor(Generic[RowT]):
    """Final closure pass — FIX for the SECOND real concurrency bug (see
    the detailed comment in `Database.execute()`): FULLY, EAGERLY reads
    the part of `sqlite3.Cursor` that is needed (result rows +
    `lastrowid`/`rowcount`) so that even if the caller calls
    `.fetchone()`/`.fetchall()` AFTER the connection has ALREADY been
    RETURNED to the pool, it does NOT DEPEND on any live connection
    state."""

    __slots__ = ("_rows", "_idx", "lastrowid", "rowcount")

    def __init__(self, rows: List[RowT], lastrowid: Optional[int], rowcount: int) -> None:
        self._rows = rows
        self._idx = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchone(self) -> Optional[RowT]:
        if self._idx >= len(self._rows):
            return None
        row = self._rows[self._idx]
        self._idx += 1
        return row

    def fetchmany(self, size: int = 1) -> List[RowT]:
        chunk = self._rows[self._idx:self._idx + size]
        self._idx += len(chunk)
        return chunk

    def fetchall(self) -> List[RowT]:
        remaining = self._rows[self._idx:]
        self._idx = len(self._rows)
        return remaining

    def __iter__(self) -> Iterator[RowT]:
        return iter(self.fetchall())

    def __len__(self) -> int:
        return len(self._rows)


class Database:
    """Connection pool + transaction manager. A SINGLE instance in the
    application (created at the composition root and DI'd into all
    repositories)."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._is_memory = self.settings.db_path == ":memory:"

        # Phase 2G: each `Database` instance creates ITS OWN INDEPENDENT
        # ContextVar (previously it was module-level — see the module-level
        # comment above). Even though different instances share the SAME
        # name (the ContextVar name is for debug/repr purposes only), the
        # OBJECTS THEMSELVES are distinct, so `.get()`/`.set()` NEVER get
        # mixed up between instances.
        self._active_conn: ContextVar[Optional[sqlite3.Connection]] = ContextVar(
            f"radar_active_conn_{id(self)}", default=None
        )

        # Phase 2K (production-hardening pass): real SAVEPOINT-based nested
        # transaction semantics. PREVIOUSLY, when `transaction()` was called
        # nested, it ONLY SHARED the existing connection (no SAVEPOINT) — if
        # the calling code "swallowed" the inner block's exception (did not
        # re-raise it), the rows written up to that block were NOT rolled
        # back IMMEDIATELY, only resolved when the outermost transaction
        # finished. Now EVERY nested `transaction()` call gets its own
        # SAVEPOINT — if the inner block fails, ONLY ITS writes are rolled
        # back, the outer transaction (with its prior writes) remains
        # INTACT.
        self._savepoint_depth: ContextVar[int] = ContextVar(
            f"radar_savepoint_depth_{id(self)}", default=0
        )

        # Phase 2G: previously created but used NOWHERE. Now: in `:memory:`
        # mode there is a SINGLE, SHARED connection (`self._shared_conn`)
        # among ALL callers — even though SQLite connections are CREATED
        # with `check_same_thread=False`, this does NOT automatically make
        # them THREAD-SAFE (it only DISABLES THE CHECK) — multiple threads
        # calling `execute()` in PARALLEL on the SAME connection can cause
        # cursor state to become CORRUPTED. This lock ensures that EVERY
        # "outer" call (i.e. one NOT already inside an active transaction
        # context) uses the connection FULLY and ATOMICALLY — "inner"
        # (nested, WITHIN the SAME active transaction) calls do NOT ATTEMPT
        # to reacquire the lock (see `get_connection()` — the
        # `active is not None` early-return branch sits BEFORE the lock
        # block begins), so there is NO deadlock risk.
        self._lock = threading.Lock()

        # Final closure pass — ROOT-CAUSE FIX for a real, reproduced HIGH-
        # SEVERITY concurrency defect (see tests/concurrency/test_writer_gate.py
        # for the full reproduction + regression test). Diagnosis: nothing
        # previously bounded how many THREADS could simultaneously reach
        # `BEGIN IMMEDIATE` at once. Under sustained high write concurrency
        # (~60 simultaneous writers reproduced this reliably), dozens of
        # threads issue `BEGIN IMMEDIATE` within microseconds of each other.
        # SQLite only ever grants the write lock to ONE of them at a time
        # regardless — that part was always correct — but under that many
        # simultaneously-competing threads, GIL/OS-scheduling contention
        # produces severe, unpredictable per-statement latency (measured:
        # tens of milliseconds up to ~1 second) for whichever thread's
        # transaction IS holding the write lock. During that stall window,
        # SQLite's own busy-timeout/locking machinery can close the
        # connection's transaction out from under the stalled thread, so
        # its eventual `COMMIT` fails with "no transaction is active" even
        # though every prior statement in that same transaction succeeded.
        # This was verified NOT to be a bug in connection ownership or
        # `_active_conn` ContextVar propagation — deep tracing confirmed the
        # correct connection is tracked and reused in every observed
        # failure. It is a genuine consequence of allowing far more
        # concurrent SQLite write-transaction attempts than a single-writer
        # database and this process's CPU parallelism can support cleanly.
        #
        # FIX: bound the number of write transactions (BEGIN IMMEDIATE ..
        # COMMIT/ROLLBACK) that may be in flight at once via a bounded
        # semaphore, acquired in `transaction()`'s outermost (non-nested)
        # branch — turning an uncontrolled stampede into an orderly queue.
        # This does not change transaction/rollback/SAVEPOINT semantics,
        # does not add global (single-writer-at-a-time) serialization
        # (`db_max_concurrent_writers` defaults to 2, not 1), and does not
        # affect read-only `execute()` calls or the PostgreSQL backend
        # (real MVCC has no equivalent single-writer bottleneck). `:memory:`
        # mode already fully serializes through `self._lock` (a single
        # shared connection) and needs no separate gate.
        self._writer_gate = (
            None if self._is_memory
            else threading.BoundedSemaphore(self.settings.db_max_concurrent_writers)
        )

        # Type-safety hardening pass: exactly one of `_shared_conn`/`_pool`
        # is real per instance — `_is_memory` decides which, the other is
        # always `None`. Declaring both `Optional` explicitly, ONCE, up
        # front (rather than letting mypy infer a type from whichever
        # branch's assignment it sees first) matches that real invariant;
        # every place below that dereferences one of them does so only in
        # the branch the constructor guarantees is non-`None` for (see
        # `get_connection()`/`close()`).
        self._shared_conn: Optional[sqlite3.Connection]
        self._pool: Optional["queue.Queue[sqlite3.Connection]"]

        if self._is_memory:
            # :memory: is a SEPARATE database per connection — pooling is
            # meaningless, a SINGLE shared connection is kept.
            self._shared_conn = _connect(self.settings.db_path, self.settings.db_busy_timeout_ms)
            self._pool = None
        else:
            self._shared_conn = None
            self._pool = queue.Queue(maxsize=self.settings.db_pool_size)
            for _ in range(self.settings.db_pool_size):
                self._pool.put(_connect(self.settings.db_path, self.settings.db_busy_timeout_ms))

    @contextmanager
    def get_connection(self, timeout: float = 10.0):
        """Checks out a connection from the pool, returns it when the block
        ends. If there is an ACTIVE transaction/connection context (see
        below), a NEW connection is NOT opened / the lock is NOT reacquired
        — the existing connection is used (Unit of Work, see the
        module-level comment). If an exception occurs, a rollback is
        performed to keep the connection in a CLEAN state (regardless, the
        connection is RETURNED to the pool — it is not discarded).

        Phase 2G FIX: this method NOW ALSO sets `_active_conn` ITSELF for
        the duration of its scope (previously ONLY `transaction()` did
        this). Reason: if a service opens `with db.get_connection() as conn:`
        and, INSIDE that block (e.g. via another repository method),
        `db.execute()`/`db.get_connection()` is called AGAIN, this NESTED
        call — with `_active_conn` NOT SET — would ATTEMPT to reacquire
        `self._lock` (in `:memory:` mode), causing a DEADLOCK within the
        same thread (`threading.Lock` is NOT reentrant). Now nested calls
        detect this early and REUSE the existing connection instead of
        attempting to reacquire the lock.

        NOTE (Unit of Work semantics, UPDATED — production-hardening
        pass, Phase 6): when `get_connection()` is called nested (AT THE
        BEGIN/COMMIT LEVEL, NOT `transaction()`), it does NOT open anything
        new — it simply SHARES the existing connection. BUT `transaction()`
        ITSELF, when called nested, now opens a real SAVEPOINT (see
        `transaction()`'s own docstring) — meaning that even if an INNER
        `with db.transaction():` block raises an exception that the caller
        swallows, the rows written up to that SAVEPOINT are rolled back
        IMMEDIATELY, and the outer transaction remains intact. "All or
        nothing" is true ONLY for the OUTERMOST `transaction()` block —
        inner blocks NOW have their own SAVEPOINTs."""
        active = self._active_conn.get()
        if active is not None:
            yield active
            return

        if self._is_memory:
            # Phase 2G: this is ALWAYS an "outer" call (i.e. one where this
            # instance has NO active connection of its own) — the
            # early-return above has ALREADY caught that case. So the lock
            # can be SAFELY acquired here.
            #
            # Phase 2J FIX (Phase 1 audit finding): in the PREVIOUS version
            # this branch (a) NEVER acquired the lock with a timeout (`with
            # self._lock:` — could wait indefinitely, unlike the `timeout`
            # parameter in the pool branch) and (b) did NOT ROLL BACK on
            # exception (the pool branch does, see below) — as a result, an
            # incomplete/open transaction on the shared `:memory:`
            # connection could LEAK into subsequent (unrelated) calls. Now
            # both branches exhibit the SAME behavior.
            # see the same explanation in `__init__`: in `:memory:` mode
            # `self._shared_conn` is ALWAYS real (NOT `None`).
            assert self._shared_conn is not None
            shared_conn = self._shared_conn
            if not self._lock.acquire(timeout=timeout):
                db_pool_exhausted_total.inc()
                raise ConnectionPoolExhaustedException(
                    f"{timeout}s ərzində paylaşılan :memory: bağlantı sərbəst olmadı"
                )
            try:
                token = self._active_conn.set(shared_conn)
                try:
                    yield shared_conn
                except Exception:
                    try:
                        shared_conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass  # there was no open transaction (see the `execute()` comment below)
                    raise
                finally:
                    self._active_conn.reset(token)
            finally:
                self._lock.release()
            return

        # This point is reached ONLY when `not self._is_memory` (the
        # `if self._is_memory:` branch above ALWAYS ends with `return`) —
        # per the `__init__` invariant this means `self._pool` is REAL
        # (NOT `None`). Binding to a local variable (rather than
        # repeatedly accessing `self._pool`) lets mypy PRESERVE this
        # narrowing for the rest of the function.
        assert self._pool is not None
        pool = self._pool
        try:
            conn = pool.get(timeout=timeout)
        except queue.Empty as exc:
            db_pool_exhausted_total.inc()
            raise ConnectionPoolExhaustedException(
                f"{timeout}s ərzində boş bağlantı tapılmadı (pool ölçüsü={self.settings.db_pool_size})"
            ) from exc
        token = self._active_conn.set(conn)
        try:
            yield conn
        except Exception:
            # Production-hardening pass (a real concurrency bug FOUND via
            # load testing): this block ALSO triggers for `db.execute()`
            # (a SINGLE, autocommit statement — it NEVER opens a `BEGIN`),
            # NOT ONLY for `db.transaction()` itself (which ALREADY rolls
            # back in ITS OWN try/except). Meaning that here there is
            # OFTEN no open transaction — the ROLLBACK attempt fails, AS
            # EXPECTED. PREVIOUSLY ONLY `sqlite3.OperationalError` was
            # caught, BUT under high concurrency (when many "database is
            # locked" exceptions occur at the same time), CPython's sqlite3
            # module sometimes returns this SAME "no transaction is
            # active" error as `sqlite3.DatabaseError` — the PARENT class
            # of `sqlite3.OperationalError` — the narrow `except` did NOT
            # CATCH this, so the ORIGINAL "database is locked" error (AND
            # `retry_on_locked`'s chance to catch it and RETRY) was lost,
            # and this SECONDARY "no transaction active" error leaked to
            # the caller INSTEAD. Catching `sqlite3.Error` (the PARENT
            # class of ALL sqlite3 exceptions) closes this gap — the goal
            # has ALWAYS been "if there is nothing to roll back, silently
            # move on".
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass  # there was no open transaction
            raise
        finally:
            self._active_conn.reset(token)
            pool.put(conn)

    @contextmanager
    def transaction(self, timeout: float = 10.0):
        """`with db.transaction() as conn:` — BEGIN IMMEDIATE / COMMIT /
        ROLLBACK are handled automatically. The caller no longer commits/
        rolls back (§2: "conn.commit() will not be done manually"). ANY
        `db.execute()`/repository method called INSIDE this block (on the
        same thread) AUTOMATICALLY joins the SAME connection/transaction
        (this is already ensured by `get_connection()` ITSELF — see the
        Phase 2G comment there).

        NESTED CALL (production-hardening pass, Phase 6): uses a real
        SAVEPOINT (see the `_savepoint_depth` comment in `__init__`) —
        PREVIOUSLY a nested `transaction()` ONLY shared the connection (no
        SAVEPOINT), meaning that if the inner block's exception was
        swallowed by the caller (not re-raised), the rows written up to
        that block were NOT rolled back IMMEDIATELY. Now EVERY nested call
        gets its OWN SAVEPOINT — if the inner block fails, ONLY ITS writes
        are rolled back, the outer transaction (with its prior writes)
        remains INTACT."""
        already_active = self._active_conn.get()
        if already_active is not None:
            depth = self._savepoint_depth.get() + 1
            depth_token = self._savepoint_depth.set(depth)
            sp_name = f"radar_sp_{depth}"
            already_active.execute(f"SAVEPOINT {sp_name}")
            try:
                yield already_active
                already_active.execute(f"RELEASE SAVEPOINT {sp_name}")
            except Exception:
                # Defensive line (see the detailed comment in the outer
                # transaction branch below, SAME class of risk): if the
                # outer transaction has ALREADY (unexpectedly) closed,
                # these SAVEPOINT operations THEMSELVES may raise
                # `sqlite3.Error` — swallowed so it does NOT mask the
                # ORIGINAL exception.
                try:
                    already_active.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                    already_active.execute(f"RELEASE SAVEPOINT {sp_name}")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._savepoint_depth.reset(depth_token)
            return

        # Phase 2J FIX (Phase 1 audit finding): `retry_on_locked` was
        # PREVIOUSLY fully implemented, BUT dead code, used NOWHERE. It
        # cannot be applied HERE as a decorator (re-calling the part of the
        # generator AFTER `yield` would be wrong — the calling code's side
        # effects have already executed), so the SAME backoff logic is
        # applied DIRECTLY to the `BEGIN IMMEDIATE` step — this is the
        # ONLY step WITHOUT side effects (no row has been written yet).
        max_attempts = self.settings.db_retry_attempts
        backoff = self.settings.db_retry_backoff_seconds

        # Final closure pass — root-cause fix (see the `self._writer_gate`
        # comment in `__init__`): imposes ORDERING among the OUTERMOST
        # (i.e. those that will actually open a real BEGIN IMMEDIATE) write
        # transactions so that dozens of threads do NOT STORM
        # `BEGIN IMMEDIATE` AT THE SAME TIME. In `:memory:` mode
        # `self._writer_gate` is `None` (already FULLY SERIALIZED via
        # `self._lock`, no extra gate is NEEDED).
        gate = self._writer_gate
        if gate is not None and not gate.acquire(timeout=timeout):
            raise ConnectionPoolExhaustedException(
                f"{timeout}s ərzində yazı (write) növbəsində sərbəst yer olmadı "
                f"(db_max_concurrent_writers={self.settings.db_max_concurrent_writers})"
            )
        try:
            with self.get_connection(timeout=timeout) as conn:
                for attempt in range(1, max_attempts + 1):
                    try:
                        conn.execute("BEGIN IMMEDIATE")
                        break
                    except sqlite3.Error as exc:
                        if "locked" not in str(exc).lower() or attempt == max_attempts:
                            raise TransactionException(
                                f"Verilənlər bazası kilidli qaldı ({max_attempts} cəhddən sonra): {exc}"
                            ) from exc
                        time.sleep(backoff * attempt)
                try:
                    yield conn
                    conn.execute("COMMIT")
                except Exception as exc:
                    # Bug FOUND via load testing: in rare cases (under high
                    # concurrency, e.g. `duplicate_storm`/burst scenarios),
                    # SQLite/CPython can UNEXPECTEDLY leave a transaction
                    # opened with `BEGIN IMMEDIATE` in an already-closed
                    # state (see the detailed comment in `get_connection()`)
                    # — in that case the ROLLBACK attempt ITSELF raises
                    # `sqlite3.Error`. If we do not swallow this, the
                    # ORIGINAL exception (e.g. `DuplicateEntityException`)
                    # NEVER reaches the caller — INSTEAD this SECONDARY
                    # "no transaction active" error leaks out.
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    # The `self._writer_gate` above ALMOST COMPLETELY
                    # ELIMINATES this SPECIFIC class of error (SQLite
                    # UNEXPECTEDLY closing the transaction) — BUT it can
                    # still occur (e.g. if `db_max_concurrent_writers` is
                    # set too high). We raise a structured
                    # `TransactionException` INSTEAD OF the raw sqlite3
                    # exception so the caller can recognize this as a
                    # CLEAR, expected concurrency condition (NOT a raw DB
                    # error).
                    if (
                        isinstance(exc, sqlite3.Error)
                        and "no transaction is active" in str(exc).lower()
                    ):
                        raise TransactionException(
                            "Tranzaksiya yüksək konkurrensiya altında SQLite tərəfindən "
                            f"gözlənilmədən bağlanıb (COMMIT/ROLLBACK uğursuz oldu): {exc}"
                        ) from exc
                    raise
        finally:
            if gate is not None:
                gate.release()

    @retry_on_locked()
    def execute(self, sql: str, params: tuple = ()) -> "_MaterializedCursor[sqlite3.Row]":
        """Shortcut for a single-statement, autocommit query — for
        SENSITIVE multi-step operations use `transaction()`.
        `@retry_on_locked` — a single statement can be retried WITHOUT SIDE
        EFFECTS (if it fails with a "database is locked" error, it means
        NOTHING was written, so it is SAFE to call the WHOLE function
        again).

        Final closure pass — FIX for the SECOND real concurrency bug (FOUND
        via load testing, surfacing via `radar_repository.get_by_code()`
        as an `IndexError: tuple index out of range`): PREVIOUSLY this
        method did `with self.get_connection() as conn: return conn.execute(
        sql, params)` — the `with` block EXITS IMMEDIATELY together with
        the `return`, meaning the connection is RETURNED TO THE POOL, BUT
        the returned `sqlite3.Cursor` has NOT YET READ ITS ROWS (the caller
        calls `.fetchone()` SEPARATELY, on a later line). Under high
        concurrency this is a REAL race: ANOTHER thread can pull the SAME
        (now considered "free") connection from the pool and execute a NEW
        statement — the FIRST thread's not-yet-read cursor gets CORRUPTED
        AS A RESULT. Fix: the result rows (+ `lastrowid`/`rowcount`) are
        FULLY read WHILE the connection is STILL HELD and packaged into an
        independent `_MaterializedCursor` — the returned object NO LONGER
        DEPENDS on any live connection state."""
        with self.get_connection() as conn:
            cur = conn.execute(sql, params)
            rows: List[sqlite3.Row] = cur.fetchall()
            return _MaterializedCursor(rows, cur.lastrowid, cur.rowcount)

    def close(self) -> None:
        if self._is_memory:
            assert self._shared_conn is not None  # see __init__: ALWAYS real in :memory: mode
            self._shared_conn.close()
            return
        assert self._pool is not None  # see __init__: ALWAYS real in non-:memory: mode
        while not self._pool.empty():
            self._pool.get().close()
