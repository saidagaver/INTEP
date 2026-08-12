"""tests/integration/scripts/test_worker_healthcheck.py — Production
readiness audit: `scripts/run_worker.py`-in prosesi HTTP dinləmədiyi üçün
`scripts/worker_healthcheck.py` (heartbeat-fayl-yaşı-əsaslı exec probe)
əlavə edildi (bax `k8s/deployment-worker.yaml`/`docker-compose.yml`).
Alt-proses QƏSDƏN istifadə olunur (bax `test_verify_backup_restore.py`-
dəki eyni izahat: `RADAR_LOG_DIR` mühit dəyişəni + `get_settings()`-in
prosesə-məxsus keşi)."""
import os
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "worker_healthcheck.py"


def _run(log_dir: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["RADAR_LOG_DIR"] = str(log_dir)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
        encoding="utf-8",
        env=env,
    )


def test_missing_heartbeat_file_is_unhealthy(tmp_path):
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "heartbeat file not found" in result.stderr


def test_fresh_heartbeat_file_is_healthy(tmp_path):
    heartbeat_file = tmp_path / "worker_heartbeat.txt"
    heartbeat_file.write_text(str(time.time()), encoding="utf-8")
    result = _run(tmp_path)
    assert result.returncode == 0
    assert "OK" in result.stdout


def test_stale_heartbeat_file_is_unhealthy(tmp_path):
    heartbeat_file = tmp_path / "worker_heartbeat.txt"
    heartbeat_file.write_text(str(time.time()), encoding="utf-8")
    stale_time = time.time() - 3600
    os.utime(heartbeat_file, (stale_time, stale_time))
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "is stale" in result.stderr
