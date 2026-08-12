#!/usr/bin/env python3
"""
scripts/restore.py — Backup Security / Disaster
Recovery. BEFORE restoring: (1) SHA256 hash verification (the file has
not been corrupted), (2) HMAC signature verification (the file has not
been modified since backup.py). Restore is REJECTED if EITHER check
fails.

Usage:
    python3 scripts/restore.py <backup_path.db> [target_db_path]
"""
import hashlib
import hmac
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.config import get_settings


class BackupIntegrityError(Exception):
    pass


def verify_and_restore(backup_path: Path, target_db_path: Path) -> None:
    meta_path = backup_path.with_suffix(".meta.json")
    if not meta_path.exists():
        raise BackupIntegrityError(f"Metadata file not found: {meta_path}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    actual_sha256 = hashlib.sha256(backup_path.read_bytes()).hexdigest()
    if actual_sha256 != meta["sha256"]:
        raise BackupIntegrityError(
            f"SHA256 MISMATCH — the file may be corrupted or has been modified "
            f"(expected={meta['sha256']}, found={actual_sha256})"
        )

    settings = get_settings()
    expected_signature = hmac.new(settings.token_signing_key.encode("utf-8"),
                                   actual_sha256.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_signature, meta["signature"]):
        raise BackupIntegrityError(
            "SIGNATURE MISMATCH — this backup may have been tampered with "
            "(or was created with a different RADAR_TOKEN_SIGNING_KEY)"
        )

    shutil.copy2(backup_path, target_db_path)
    print(f"Restore VERIFIED and completed: {backup_path} -> {target_db_path}")


if __name__ == "__main__":
    # Staging-readiness pass: force UTF-8 stdout/stderr so status text
    # doesn't crash with UnicodeEncodeError on a Windows console whose
    # active codepage isn't UTF-8. Scoped to CLI invocation
    # only — `verify_and_restore()` is also called as a library function by
    # `verify_backup_restore.py`, which manages its own stdout encoding.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/restore.py <backup_path.db> [target_db_path]")
        sys.exit(1)
    backup = Path(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(get_settings().db_path)
    try:
        verify_and_restore(backup, target)
    except BackupIntegrityError as e:
        print(f"RESTORE REJECTED: {e}")
        sys.exit(2)
