#!/usr/bin/env python3
"""
scripts/run_worker.py — for running background workers as a separate
PROCESS (§19). Stopped with Ctrl+C.

Production readiness audit: NEITHER `docker-compose.yml` NOR
`k8s/deployment-worker.yaml` had ANY healthcheck/liveness-probe for
this process (unlike the HTTP `app` process, the worker has NO port to
listen on) — as a result a hung/deadlocked (BUT not crashed) worker
thread would NEVER be detected and RESTARTED. Now, on EVERY tick
(below, `_HEARTBEAT_INTERVAL_SECONDS`) ALL workers' `is_alive()` is
checked — if all are alive, `worker_heartbeat.txt` (see
`RADAR_LOG_DIR`) is TOUCHED; if a worker has died, the heartbeat STOPS
AND `scripts/worker_healthcheck.py` (exec probe) detects this via the
stale file timestamp.
"""
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.composition_root import build_container
from radar_sistemi.app.config.settings import get_settings

_HEARTBEAT_INTERVAL_SECONDS = 5
HEARTBEAT_FILENAME = "worker_heartbeat.txt"


def _heartbeat_path() -> Path:
    return Path(get_settings().log_dir) / HEARTBEAT_FILENAME


def main() -> None:
    # Staging-readiness pass: force UTF-8 stdout/stderr so Azerbaijani
    # status text doesn't crash with UnicodeEncodeError on a Windows
    # console whose active codepage isn't UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    container = build_container()
    workers = [container.notification_worker, container.image_processing_worker,
               container.cleanup_worker, container.archive_worker]

    for w in workers:
        w.start()

    heartbeat_file = _heartbeat_path()
    heartbeat_file.parent.mkdir(parents=True, exist_ok=True)

    print(f"{len(workers)} worker(s) started. Press Ctrl+C to stop.")

    running = True

    def _stop(signum, frame):
        nonlocal running
        print("Stopping...")
        running = False
        for w in workers:
            w.stop()
        try:
            heartbeat_file.unlink(missing_ok=True)
        except OSError:
            pass
        sys.exit(0)

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    while running:
        time.sleep(_HEARTBEAT_INTERVAL_SECONDS)
        if all(w.is_alive() for w in workers):
            heartbeat_file.write_text(str(time.time()), encoding="utf-8")
        else:
            print("WARNING: at least one worker thread has died — heartbeat NOT being updated.", file=sys.stderr)


if __name__ == "__main__":
    main()
