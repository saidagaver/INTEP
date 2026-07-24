#!/usr/bin/env python3
"""
scripts/worker_healthcheck.py — Production readiness audit:
`scripts/run_worker.py`'s process does not listen on HTTP, so the SAME
method (HTTP GET) used by the HEALTHCHECK in `Dockerfile`/the probes in
`k8s/deployment-app.yaml` does not work here. INSTEAD, `run_worker.py`
touches a heartbeat file on every tick (when all worker threads are
`is_alive()`) — this script checks that file's AGE AND returns an exit
code to be used as an exec-based liveness/readiness probe (see
`docker-compose.yml`/`k8s/deployment-worker.yaml`) (0=healthy, 1=NOT).
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.config.settings import get_settings  # noqa: E402

MAX_HEARTBEAT_AGE_SECONDS = 30  # explicitly wide margin over run_worker.py's 5s tick


def main() -> int:
    # See the same explanation in run_worker.py: the Windows console's
    # default encoding may not be UTF-8, which would crash on non-ASCII text.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    heartbeat_file = Path(get_settings().log_dir) / "worker_heartbeat.txt"
    if not heartbeat_file.exists():
        print(f"UĞURSUZ: heartbeat faylı yoxdur ({heartbeat_file})", file=sys.stderr)
        return 1
    age = time.time() - heartbeat_file.stat().st_mtime
    if age > MAX_HEARTBEAT_AGE_SECONDS:
        print(f"UĞURSUZ: heartbeat köhnəlib ({age:.1f}s > {MAX_HEARTBEAT_AGE_SECONDS}s)", file=sys.stderr)
        return 1
    print(f"OK: heartbeat {age:.1f}s əvvəl yenilənib")
    return 0


if __name__ == "__main__":
    sys.exit(main())
