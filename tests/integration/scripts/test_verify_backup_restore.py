"""tests/integration/scripts/test_verify_backup_restore.py — runs
`scripts/verify_backup_restore.py` in a SEPARATE subprocess as a
regression test.

A subprocess is used DELIBERATELY: the script changes environment
variables such as `RADAR_DB_PATH`/`RADAR_ENV` AND calls
`get_settings.cache_clear()` — this is a PROCESS-LOCAL cache
(`@lru_cache(maxsize=1)`). If called directly within the same pytest
process, this test would reset the global Settings seen by
PARALLEL/SUBSEQUENT tests. Subprocess isolation avoids that.
"""
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "verify_backup_restore.py"


def test_backup_restore_round_trip_and_tamper_detection():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
        encoding="utf-8",
    )
    assert result.returncode == 0, (
        f"backup/restore verification script FAILED "
        f"(exit={result.returncode}):\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert "CORRECTLY REJECTED" in result.stdout
    assert "VERIFIED END-TO-END" in result.stdout
