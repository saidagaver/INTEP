#!/usr/bin/env python3
"""
scripts/backup.py — Backup Security.

Produces a full copy of the database via SQLite's built-in `.backup()`
API (NOT a live file copy, a PROPERLY transaction-safe backup),
computes its SHA256 hash, and "signs" it with HMAC (using the SAME
signing key as in `security/tokens.py`, the SAME logic as
`EvidenceService.sign()`) — `scripts/restore.py` checks BOTH of these
BEFORE restoring.

Usage:
    python3 scripts/backup.py [output_directory]
"""
import hashlib
import hmac
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.config import get_settings


def create_backup(output_dir: Path) -> Path:
    settings = get_settings()
    if settings.db_path == ":memory:":
        raise RuntimeError("cannot back up the `:memory:` database (test environment)")

    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = output_dir / f"radar_sistemi_{timestamp}.db"

    source = sqlite3.connect(settings.db_path)
    dest = sqlite3.connect(str(backup_path))
    with dest:
        source.backup(dest)  # SQLite's built-in, transaction-safe backup API
    source.close()
    dest.close()

    sha256 = hashlib.sha256(backup_path.read_bytes()).hexdigest()
    signature = hmac.new(settings.token_signing_key.encode("utf-8"), sha256.encode("utf-8"),
                          hashlib.sha256).hexdigest()

    meta = {
        "backup_path": str(backup_path), "sha256": sha256, "signature": signature,
        "size_bytes": backup_path.stat().st_size, "created_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path = backup_path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"Backup created: {backup_path}")
    print(f"SHA256: {sha256}")
    print(f"Metadata: {meta_path}")
    return backup_path


if __name__ == "__main__":
    # Staging-readiness pass: force UTF-8 stdout/stderr so Azerbaijani
    # status text doesn't crash with UnicodeEncodeError on a Windows
    # console whose active codepage isn't UTF-8. Scoped to CLI invocation
    # only — `create_backup()` is also called as a library function by
    # `verify_backup_restore.py`, which manages its own stdout encoding.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "backups"
    create_backup(out_dir)
