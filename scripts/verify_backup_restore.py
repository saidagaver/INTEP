#!/usr/bin/env python3
"""
scripts/verify_backup_restore.py — "Never claim a backup is valid unless
restore verification exists."

This script tests `scripts/backup.py`/`scripts/restore.py` END-TO-END
against a REAL SQLite file:

  1. Creates a TEMPORARY database with real, seeded data (uses the SAME
     function as `scripts/seed_demo_data.py`).
  2. Produces a REAL backup via `scripts/backup.py: create_backup()`.
  3. Restores it to a NEW target via `scripts/restore.py:
     verify_and_restore()`.
  4. Verifies that the RESTORED database's TABLE/ROW counts match the
     SOURCE EXACTLY (not just "the file was copied" — a CONTENT check).
  5. NEGATIVE TEST: TAMPERS with the backup file and confirms that
     `verify_and_restore()` REJECTS IT (otherwise the integrity check
     would SILENTLY pass — this is the MOST IMPORTANT check: it tests
     the claim "integrity checking EXISTS" ITSELF).

Note: `get_settings()` is a process-local `@lru_cache(maxsize=1)` (see
`config/settings.py`), so `backup.py`/`restore.py`/`composition_root.py`
ALL share the SAME function object — to change configuration it is
enough to write environment variables to `os.environ` and call
`get_settings.cache_clear()` (no monkeypatching needed, they all see the
SAME cache).

Usage (in CI, or for manual operational verification):
    python3 scripts/verify_backup_restore.py

Exit code 0 on success, non-zero if ANY step fails.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

# Python's default stdout encoding on Windows follows the active console
# codepage (often cp1252/cp437, not UTF-8) unless PYTHONUTF8/
# PYTHONIOENCODING is set — without this, a non-ASCII print() (e.g. an
# em dash) could crash with UnicodeEncodeError before any real work runs.
# Force UTF-8 explicitly so this operational script is reliable regardless
# of the invoking shell's codepage. Guarded with hasattr because test
# harnesses may capture stdout with a stream that lacks reconfigure().
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.config.settings import get_settings  # noqa: E402
from radar_sistemi.app.composition_root import build_container  # noqa: E402

from scripts.backup import create_backup  # noqa: E402
from scripts.restore import BackupIntegrityError, verify_and_restore  # noqa: E402
from scripts.seed_demo_data import seed_demo_data  # noqa: E402


def _table_row_counts(db_path: Path) -> dict:
    conn = sqlite3.connect(str(db_path))
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()]
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    finally:
        conn.close()


def main() -> int:
    work_dir = Path(tempfile.mkdtemp(prefix="az_radar_backup_verify_"))
    source_db = work_dir / "source.db"
    backups_dir = work_dir / "backups"
    restored_db = work_dir / "restored.db"

    print(f"[1/5] Temporary working directory: {work_dir}")

    # All `get_settings()` callers (backup.py, restore.py,
    # composition_root.py) will see the SAME cached Settings.
    os.environ["RADAR_ENV"] = "development"
    os.environ["RADAR_DB_PATH"] = str(source_db)
    os.environ["RADAR_TOKEN_SIGNING_KEY"] = "verify-backup-restore-fixed-key-not-for-production"
    os.environ["RADAR_ARCHIVE_STORAGE_DIR"] = str(work_dir / "archive")
    os.environ["RADAR_LOG_DIR"] = str(work_dir / "logs")
    get_settings.cache_clear()

    try:
        container = build_container()
        try:
            container.authorization_service.seed_defaults()
            container.authentication_service.create_admin(
                None, "verify.admin", "Str0ng!Passw0rd#2026", role="SuperAdmin"
            )
            seed_demo_data(container, "verify.admin")
        finally:
            container.db.close()
        print(f"[1/5] Source database created AND seeded: {source_db}")

        source_counts = _table_row_counts(source_db)
        total_source_rows = sum(source_counts.values())
        print(f"[2/5] Source database has {len(source_counts)} tables, {total_source_rows} rows.")

        backup_path = create_backup(backups_dir)
        print(f"[3/5] Backup created: {backup_path}")

        verify_and_restore(backup_path, restored_db)
        print(f"[4/5] Restore VERIFIED: {restored_db}")

        restored_counts = _table_row_counts(restored_db)
        if restored_counts != source_counts:
            diff = {
                t: (source_counts.get(t), restored_counts.get(t))
                for t in set(source_counts) | set(restored_counts)
                if source_counts.get(t) != restored_counts.get(t)
            }
            print(f"ERROR: restored database DIFFERS from source: {diff}")
            return 1
        print(f"[4/5] Row counts match EXACTLY ({total_source_rows} rows, {len(source_counts)} tables).")

        # [5/5] NEGATIVE TEST: a tampered backup must be REJECTED.
        tampered_path = backups_dir / "tampered.db"
        shutil.copy2(backup_path, tampered_path)
        shutil.copy2(backup_path.with_suffix(".meta.json"), tampered_path.with_suffix(".meta.json"))
        with open(tampered_path, "r+b") as f:
            f.seek(100)
            byte = f.read(1)
            f.seek(100)
            f.write(bytes([byte[0] ^ 0xFF]))  # one byte is CHANGED

        try:
            verify_and_restore(tampered_path, work_dir / "should_not_exist.db")
            print("ERROR: the tampered backup was NOT REJECTED — integrity checking DOES NOT WORK!")
            return 1
        except BackupIntegrityError:
            print("[5/5] Tampered backup was CORRECTLY REJECTED (integrity check WORKS).")

        print("\nRESULT: backup/restore VERIFIED END-TO-END (content + integrity check).")
        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
