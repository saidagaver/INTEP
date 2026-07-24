"""tests/integration/database/test_schema_sql_sync.py — Phase 2E regression guard.

CONTEXT: the Phase 1 audit found `schema.sql` was stale — byte-identical to
migration 0001 only (27 tables), silently missing all 27 tables added by
migrations 0002-0004, despite being labeled "the full reference schema."
This test makes that specific failure mode permanently impossible to ship
unnoticed: it applies every file in `migrations/` to a fresh in-memory
database, applies `schema.sql` to a SEPARATE fresh in-memory database, and
asserts the two produce the same set of tables (and the same column set per
table). If a future migration is added without regenerating `schema.sql`
(via `scripts/regenerate_schema_sql.py`), this test fails with a precise,
actionable message instead of the drift going unnoticed for years.
"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent.parent
MIGRATIONS_DIR = ROOT / "migrations"
SCHEMA_SQL_PATH = ROOT / "schema.sql"

_BOOTSTRAP_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    filename    TEXT NOT NULL,
    applied_at  TEXT NOT NULL
);
"""


def _tables_and_columns(conn: sqlite3.Connection) -> dict:
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence' ORDER BY name"
    ).fetchall()
    result = {}
    for (name,) in tables:
        cols = conn.execute(f"PRAGMA table_info('{name}')").fetchall()
        result[name] = sorted(c[1] for c in cols)  # c[1] = column name
    return result


def _build_from_migrations() -> dict:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_BOOTSTRAP_SQL)
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        conn.executescript(path.read_text(encoding="utf-8"))
    conn.commit()
    result = _tables_and_columns(conn)
    conn.close()
    return result


def _build_from_schema_sql() -> dict:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_SQL_PATH.read_text(encoding="utf-8"))
    conn.commit()
    result = _tables_and_columns(conn)
    conn.close()
    return result


def test_schema_sql_has_same_tables_as_migrations():
    from_migrations = _build_from_migrations()
    from_schema_sql = _build_from_schema_sql()

    migrations_only = set(from_migrations) - set(from_schema_sql)
    schema_sql_only = set(from_schema_sql) - set(from_migrations)

    assert not migrations_only, (
        f"\n\nschema.sql is STALE: migrations/ define these tables that "
        f"schema.sql is MISSING: {sorted(migrations_only)}\n"
        f"Fix: run `python3 scripts/regenerate_schema_sql.py` and commit "
        f"the result.\n"
    )
    assert not schema_sql_only, (
        f"\n\nschema.sql defines tables that no longer exist in migrations/: "
        f"{sorted(schema_sql_only)} — schema.sql may be out of date in the "
        f"other direction (e.g. a migration was renamed/removed). "
        f"Fix: run `python3 scripts/regenerate_schema_sql.py`.\n"
    )


def test_schema_sql_has_same_columns_per_table_as_migrations():
    from_migrations = _build_from_migrations()
    from_schema_sql = _build_from_schema_sql()

    mismatches = []
    for table in sorted(set(from_migrations) & set(from_schema_sql)):
        if from_migrations[table] != from_schema_sql[table]:
            mismatches.append((table, from_migrations[table], from_schema_sql[table]))

    assert not mismatches, (
        "\n\nschema.sql has column mismatches vs. migrations/ for: "
        + ", ".join(m[0] for m in mismatches)
        + "\nFix: run `python3 scripts/regenerate_schema_sql.py` and commit the result.\n"
    )
