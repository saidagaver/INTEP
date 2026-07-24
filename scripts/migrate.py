#!/usr/bin/env python3
"""
scripts/migrate.py — CLI for applying database migrations.

Usage:
    python3 scripts/migrate.py            # apply pending migrations
    python3 scripts/migrate.py --status    # show applied migrations
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.config import get_settings
from radar_sistemi.app.core.database import Database
from radar_sistemi.app.core.migrator import applied_migrations, apply_pending_migrations


def main() -> None:
    # Force UTF-8 stdout/stderr so status text (which may contain
    # non-ASCII characters) doesn't crash with UnicodeEncodeError on a
    # Windows console whose active codepage isn't UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Intelligent National Traffic Enforcement Platform migration tool")
    parser.add_argument("--status", action="store_true", help="Show applied migrations")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[1]
    db = Database(get_settings())

    if args.status:
        rows = applied_migrations(db)
        if not rows:
            print("No migrations have been applied yet.")
        for version, filename, applied_at in rows:
            print(f"{version}  {filename:<40}  {applied_at}")
        return

    applied = apply_pending_migrations(db, base_dir / "migrations")
    if applied:
        print(f"{len(applied)} migration(s) applied:")
        for name in applied:
            print(f"  - {name}")
    else:
        print("No pending migrations (database is already up to date).")


if __name__ == "__main__":
    main()
