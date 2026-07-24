"""
app/core/migrator.py — v5: a minimal migration tool that applies the
numbered `.sql` files in the `migrations/` folder IN ORDER (a simple,
stdlib-only analog of Alembic — no extra package is REQUIRED).

Each migration is recorded in the `schema_migrations` table (version,
applied date) so that an already-applied file does NOT run AGAIN. Files
must follow the `NNNN_name.sql` format (e.g. `0001_initial_schema.sql`) —
ordering is by the numeric prefix.
"""
import re
from pathlib import Path
from typing import List

from .database import Database
from .logger import get_logger
from ..utils.datetime_utils import now_azt

logger = get_logger("core.migrator")

_FILENAME_RE = re.compile(r"^(\d+)_.*\.sql$")

_BOOTSTRAP_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    filename    TEXT NOT NULL,
    applied_at  TEXT NOT NULL
);
"""


def _migration_files(migrations_dir: Path) -> List[Path]:
    # Type-safety hardening pass: `re.Match.match()` is `Optional` — the
    # PREVIOUS version filtered with one `.match()` call (line's own `if`)
    # then re-matched from scratch inside the `sorted(key=...)` lambda,
    # which mypy cannot connect back to the filter (a fresh `.match()` call
    # is a fresh `Optional[Match[str]]`, regardless of what an earlier,
    # textually-separate `.match()` call on the same string established).
    # Matching ONCE per file via the walrus operator and carrying the
    # extracted version string alongside the path avoids the redundant
    # re-match entirely (same filtering, same sort-by-numeric-prefix-string
    # order as before) while letting mypy see there is no `None` in play.
    matches = [
        (p, m.group(1))
        for p in migrations_dir.glob("*.sql")
        if (m := _FILENAME_RE.match(p.name)) is not None
    ]
    return [p for p, _version in sorted(matches, key=lambda pair: pair[1])]


def apply_pending_migrations(db: Database, migrations_dir: Path) -> List[str]:
    """Applies all not-yet-applied migrations IN ORDER.
    Returns: the list of file names applied during this call."""
    applied_now: List[str] = []
    with db.get_connection() as conn:
        conn.executescript(_BOOTSTRAP_SQL)

        applied_versions = {
            row[0] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }

        for path in _migration_files(migrations_dir):
            # `_migration_files()` returns only files matching
            # `_FILENAME_RE` (see its own comment) — this `match` is
            # ALWAYS successful.
            match = _FILENAME_RE.match(path.name)
            assert match is not None
            version = match.group(1)
            if version in applied_versions:
                continue
            sql = path.read_text(encoding="utf-8")
            try:
                # NOTE: sqlite3.Connection.executescript() ITSELF performs
                # an implicit COMMIT (closes any pending transaction
                # beforehand) — so we do NOT wrap this in an additional
                # BEGIN/COMMIT (otherwise a "no transaction is active"
                # error would occur). Since the statements in each
                # migration are `IF NOT EXISTS`, this is idempotent in
                # practice.
                conn.executescript(sql)
                conn.execute(
                    "INSERT INTO schema_migrations (version, filename, applied_at) VALUES (?, ?, ?)",
                    (version, path.name, now_azt().isoformat()),
                )
            except Exception:
                logger.error(f"Miqrasiya UĞURSUZ oldu: {path.name}")
                raise
            logger.info(f"Miqrasiya tətbiq olundu: {path.name}")
            applied_now.append(path.name)

    return applied_now


def applied_migrations(db: Database) -> List[tuple]:
    with db.get_connection() as conn:
        conn.executescript(_BOOTSTRAP_SQL)
        return conn.execute(
            "SELECT version, filename, applied_at FROM schema_migrations ORDER BY version"
        ).fetchall()
