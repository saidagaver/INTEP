"""
app/core/migrator_postgres.py — PostgreSQL bootstrap application.

**HONESTY STATEMENT**: this module HAS BEEN WRITTEN AND reviewed for
logical correctness, BUT has NOT been EXECUTED against a real PostgreSQL
instance (this sandbox has no network-accessible Postgres server, see
`docs/postgres-migration.md`).

**Why this is a SEPARATE, simplified module from `core/migrator.py`**:
the SQLite migration chain (`migrations/000N_*.sql`) applies EACH version
separately, in order, and tracks it in the `schema_migrations` table.
REPEATING the same ARCHITECTURE for Postgres (MANUALLY writing a Postgres
equivalent of every SQLite migration and keeping both IN PARALLEL) carries
a high risk of transcription error — this is EXACTLY the problem
`scripts/generate_postgres_schema.py` ITSELF was written to AVOID (see
that script's comment).

INSTEAD: this module applies `schema_postgres.sql` (a mechanically
generated, SINGLE consolidated schema) ONLY ONCE, ONLY WHEN the database
is COMPLETELY EMPTY (no tables exist) — it is an "initial bootstrap"
operation, NOT an incremental migration SYSTEM. AFTER the initial
bootstrap, schema changes require hand-written Postgres migrations (or a
real tool like Alembic) — see "Remaining steps" in
`docs/postgres-migration.md`."""
from pathlib import Path

from .database_postgres import PostgresDatabase
from .logger import get_logger

logger = get_logger("core.migrator_postgres")

# Real Docker Compose integration validation pass: `app`/`worker` (and, in
# `k8s/`, multiple `app` replicas) can start CONCURRENTLY against a
# freshly-created, EMPTY database. A live race was observed: both
# processes' "does any table exist?" check ran before either had created
# anything, so both then attempted to apply `schema_postgres.sql`
# simultaneously — one lost with a `psycopg2.errors.UniqueViolation` on
# Postgres's own implicit `pg_type` entry for the first table created
# (`schema_migrations`). Docker's `restart: unless-stopped` masked this
# (the loser simply restarted and found the tables already there on its
# second attempt) — but "self-heals via a crash-restart cycle" is not the
# same as "correct," and a orchestrator without an automatic restart
# policy would surface this as a real, non-transient failure. A Postgres
# session-level advisory lock (scoped to a single connection, released
# automatically when that connection is returned — see `finally` below)
# serializes the check-and-apply sequence across every concurrent caller,
# using only the database itself for coordination (no extra
# infrastructure, matching this module's existing "no new moving parts"
# design). The lock ID is an arbitrary, fixed 32-bit constant private to
# this one operation.
_BOOTSTRAP_ADVISORY_LOCK_ID = 872341


def _has_any_table_on(conn) -> bool:
    cur = conn.execute(
        "SELECT COUNT(*) AS c FROM information_schema.tables WHERE table_schema = 'public'"
    )
    row = cur.fetchone()
    # `PostgresDatabase` is ALWAYS configured with `cursor_factory=
    # RealDictCursor` (see `database_postgres.py: PostgresDatabase.
    # __init__`) — the result row ALWAYS comes back in a dict-like
    # (`RealDictRow`) form. `SELECT COUNT(*)` ALWAYS returns EXACTLY one
    # row (even on an empty table, with `count=0`) — `None` is NOT
    # PRACTICALLY possible.
    assert row is not None
    return row["c"] > 0


def bootstrap_if_empty(db: PostgresDatabase, schema_sql_path: Path) -> bool:
    """Applies `schema_postgres.sql` if the database is COMPLETELY EMPTY,
    returns: whether the bootstrap ACTUALLY ran (`True`) or was SKIPPED
    because tables already existed (`False`).

    "Check, then apply" (check-then-apply) ALL happens on the SAME
    connection AND under one advisory lock — see the module-level comment;
    this is REQUIRED for this method to be SAFE against being called from
    EVERYWHERE (multiple containers/replicas) AT THE SAME TIME."""
    with db.get_connection() as conn:
        conn.execute(f"SELECT pg_advisory_lock({_BOOTSTRAP_ADVISORY_LOCK_ID})")
        try:
            if _has_any_table_on(conn):
                logger.info("PostgreSQL bazasında artıq cədvəllər mövcuddur — bootstrap ATLANDI.")
                return False

            sql_text = schema_sql_path.read_text(encoding="utf-8")
            # NOTE: psycopg2's `cursor.execute()` can send multiple
            # `;`-separated statements as a SINGLE query without
            # parameters (relying on this capability of libpq) — there is
            # NO psycopg2 equivalent of `executescript()`. `conn.cursor()`
            # (RAW, NOT `_PgConnectionAdapter.execute()`) is used
            # DELIBERATELY — this is one big DDL script, there is NO NEED
            # for the `RETURNING id` transformation (see
            # `database_postgres.py: _maybe_append_returning_id`).
            cur = conn.cursor()
            cur.execute(sql_text)
            conn.commit()
            logger.info(f"PostgreSQL bootstrap tətbiq olundu: {schema_sql_path.name}")
            return True
        finally:
            conn.execute(f"SELECT pg_advisory_unlock({_BOOTSTRAP_ADVISORY_LOCK_ID})")
