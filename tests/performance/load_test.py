#!/usr/bin/env python3
"""
tests/performance/load_test.py — Production-hardening pass (Phase 13,
performance engineering). A REAL, RUNNABLE load-test harness against the
ACTUAL application (real FastAPI app, real `TrafficProcessingService`, real
SQLite-backed `Database` with its real connection pool/retry/SAVEPOINT
logic) — not a mock, not a fabricated benchmark.

WHAT THIS MEASURES (honestly): in-process ASGI request/response cycles
through Starlette's `TestClient` (real middleware stack: correlation-ID,
rate limiting, RBAC, JSON (de)serialization, the real
`TrafficProcessingService.process_pass()` transaction) driven by a real
`ThreadPoolExecutor`, against a REAL on-disk SQLite file (not `:memory:`,
so genuine file-locking/busy-timeout/retry behavior is exercised).

WHAT THIS DOES NOT MEASURE (see tests/performance/README.md for the full
breakdown, and the final report's infrastructure-dependent section):
  - Real OS-level TCP/HTTP network overhead (TestClient is in-process ASGI).
  - PostgreSQL at scale (this sandbox has no live Postgres server —
    `core/database_postgres.py` exists and is unit-tested against a fake
    pool, NOT load-tested here).
  - True multi-pod horizontal scaling (would require a real Kubernetes
    cluster running k8s/*.yaml — not available in this sandbox).
  - The full target scale of 1,200 concurrent radars / 1,000,000 vehicles
    in a single run (would take far longer than one interactive session;
    every parameter below is CLI-configurable specifically so this exact
    script can be re-run at full target scale against real infrastructure).

Usage:
    python -m tests.performance.load_test --requests 5000 --concurrency 100
    python -m tests.performance.load_test --scenario duplicate_storm --groups 200 --group-size 10
    python -m tests.performance.load_test --all --requests 2000 --concurrency 100
"""
import argparse
import dataclasses
import json
import random
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi.testclient import TestClient  # noqa: E402

from radar_sistemi.app.api.app import create_app  # noqa: E402
from radar_sistemi.app.config.settings import get_settings  # noqa: E402
from radar_sistemi.app.schemas.dto import RadarRegistrationDTO  # noqa: E402
from scripts.seed_demo_data import seed_demo_data  # noqa: E402


# ---------------------------------------------------------------------
# Metrics helpers
# ---------------------------------------------------------------------

def _percentile(sorted_values, pct):
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * pct
    f, c = int(k), min(int(k) + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def _extract_prometheus_counter(metrics_text, metric_name):
    """`radar_passes_processed_total{...} 42.0` sətirlərini cəmləyir
    (label-lərdən asılı olmayaraq) — real /metrics scrape-i qəsdən istifadə
    olunur (özümüzün əlavə "test only" sayğacını YAZMAQ ƏVƏZİNƏ)."""
    total = 0.0
    for line in metrics_text.splitlines():
        if line.startswith("#") or not line.startswith(metric_name):
            continue
        try:
            total += float(line.rsplit(" ", 1)[1])
        except (IndexError, ValueError):
            continue
    return total


@dataclasses.dataclass
class ScenarioReport:
    scenario: str
    total_requests: int
    wall_clock_seconds: float
    throughput_rps: float
    http_2xx: int
    http_non_2xx: int
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    db_rows_delta: int
    metric_processed_delta: float
    metric_duplicate_delta: float
    notes: str = ""

    def print_table(self):
        print(f"\n--- {self.scenario} ---")
        print(f"  requests           : {self.total_requests}")
        print(f"  wall clock         : {self.wall_clock_seconds:.3f}s")
        print(f"  throughput         : {self.throughput_rps:.1f} req/s")
        print(f"  http 2xx / non-2xx : {self.http_2xx} / {self.http_non_2xx}")
        print(f"  latency p50/p95/p99/max (ms): "
              f"{self.p50_ms:.1f} / {self.p95_ms:.1f} / {self.p99_ms:.1f} / {self.max_ms:.1f}")
        print(f"  DB rows added      : {self.db_rows_delta}")
        print(f"  metric: processed+ : {self.metric_processed_delta:.0f}   duplicate+: {self.metric_duplicate_delta:.0f}")
        if self.notes:
            print(f"  notes              : {self.notes}")


# ---------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------

class LoadTestHarness:
    """Real app, real SQLite file, real HTTP surface (in-process ASGI)."""

    def __init__(self, db_path: Path, pool_size: int = 20, api_rate_limit: int = 10_000_000):
        settings = dataclasses.replace(
            get_settings(),
            db_path=str(db_path),
            db_pool_size=pool_size,
            api_rate_limit_per_ip=api_rate_limit,
            api_rate_limit_window_seconds=60,
            login_rate_limit_per_ip=api_rate_limit,
            log_level="WARNING",  # per-request INFO logs would drown out the report
        )
        self.app = create_app(settings=settings)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.container = self.app.state.container
        self.radar_codes = []
        self.token = None

    def close(self):
        self.client.__exit__(None, None, None)

    def bootstrap(self, num_radars: int):
        self.container.authorization_service.seed_defaults()
        self.container.authentication_service.create_admin(
            None, "load.admin", "Str0ng!Passw0rd#2026", role="SuperAdmin"
        )
        seed_demo_data(self.container, "load.admin")
        road_id = self.container.road_repository.add_road("Load-Test Magistralı")
        for i in range(num_radars):
            code = f"RLOAD-{i:04d}"  # validators/radar_code.py: ^[A-Z][A-Z0-9]*-\d{2,4}$ (single hyphen only)
            self.container.radar_service.register(
                "load.admin",
                RadarRegistrationDTO(
                    radar_code=code, road_id=road_id, sequence_no=i + 1,
                    speed_limit=90, serial_number=f"LOAD-SN-{i:05d}",
                ),
            )
            self.radar_codes.append(code)

        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": "load.admin", "password": "Str0ng!Passw0rd#2026"},
        )
        assert resp.status_code == 200, resp.text
        self.token = resp.json()["access_token"]

    def headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def vehicle_pass_row_count(self) -> int:
        with self.container.db.get_connection() as conn:
            return conn.execute("SELECT COUNT(*) FROM VehiclePass").fetchone()[0]

    def scrape_metrics(self) -> str:
        return self.client.get("/metrics").text

    def submit(self, plate, radar_code, instant_speed, timestamp=None, idempotency_key=None):
        """Bir HTTP sorğusu göndərir. QƏSDƏN heç bir istisnanı ÖZÜ udmur (ex.
        map-in nəticəsini pozmasın deyə) — çağıran (`_run_concurrent`) hər
        job-u fərdi qaydada icra edib istisnaları status=599 kimi qeyd edir,
        beləliklə TƏK sorğunun uğursuzluğu bütün ssenarini DAYANDIRMIR və
        uğursuzluq REPORTUN ÖZÜNDƏ (http_non_2xx) görünür — yük testinin
        MƏQSƏDİ məhz bunları AŞKARLAMAQDIR, gizlətmək DEYİL."""
        payload = {"plate": plate, "radar_code": radar_code, "instant_speed": instant_speed}
        if timestamp is not None:
            payload["timestamp"] = timestamp
        if idempotency_key is not None:
            payload["idempotency_key"] = idempotency_key
        t0 = time.perf_counter()
        resp = self.client.post("/api/v1/passes", json=payload, headers=self.headers())
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return latency_ms, resp.status_code


def _run_concurrent(harness, jobs, concurrency, scenario_name, notes=""):
    """`jobs`: list of zero-arg callables, each performs ONE submit() and
    returns (latency_ms, status_code)."""
    rows_before = harness.vehicle_pass_row_count()
    metrics_before = harness.scrape_metrics()
    processed_before = _extract_prometheus_counter(metrics_before, "radar_passes_processed_total")
    duplicate_before = _extract_prometheus_counter(metrics_before, "radar_passes_duplicate_total")

    exception_counts = {}

    def _run_job(job):
        try:
            return job()
        except Exception as exc:  # yük testinin MƏQSƏDİ bunları AŞKARLAMAQDIR
            exception_counts[type(exc).__name__] = exception_counts.get(type(exc).__name__, 0) + 1
            return 0.0, 599

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        results = list(ex.map(_run_job, jobs))
    wall_clock = time.perf_counter() - t0

    rows_after = harness.vehicle_pass_row_count()
    metrics_after = harness.scrape_metrics()
    processed_after = _extract_prometheus_counter(metrics_after, "radar_passes_processed_total")
    duplicate_after = _extract_prometheus_counter(metrics_after, "radar_passes_duplicate_total")

    latencies = sorted(r[0] for r in results)
    statuses = [r[1] for r in results]
    http_2xx = sum(1 for s in statuses if 200 <= s < 300)

    if exception_counts:
        notes = f"{notes} | CLIENT-SIDE EXCEPTIONS (counted as non-2xx): {exception_counts}"

    return ScenarioReport(
        scenario=scenario_name,
        total_requests=len(results),
        wall_clock_seconds=wall_clock,
        throughput_rps=len(results) / wall_clock if wall_clock > 0 else 0.0,
        http_2xx=http_2xx,
        http_non_2xx=len(results) - http_2xx,
        p50_ms=_percentile(latencies, 0.50),
        p95_ms=_percentile(latencies, 0.95),
        p99_ms=_percentile(latencies, 0.99),
        max_ms=latencies[-1] if latencies else 0.0,
        db_rows_delta=rows_after - rows_before,
        metric_processed_delta=processed_after - processed_before,
        metric_duplicate_delta=duplicate_after - duplicate_before,
        notes=notes,
    )


# ---------------------------------------------------------------------
# Scenarios (Phase 13's required traffic shapes)
# ---------------------------------------------------------------------

def scenario_normal_load(harness, num_requests, concurrency):
    jobs = []
    for i in range(num_requests):
        radar = harness.radar_codes[i % len(harness.radar_codes)]
        plate = f"{i % 90 + 10:02d} LT {i % 999:03d}"
        jobs.append(lambda p=plate, r=radar, i=i: harness.submit(p, r, 60 + (i % 40)))
    return _run_concurrent(harness, jobs, concurrency, "normal_load",
                            notes=f"{concurrency} workers, steady thread-pool dispatch")


def scenario_burst(harness, num_requests, concurrency):
    """Same shape as normal_load, but with concurrency == num_requests
    (bounded by the CLI's --concurrency cap) to simulate all radars firing
    within the same instant, e.g. a shared clock-synchronized trigger."""
    burst_concurrency = min(num_requests, concurrency)
    jobs = []
    for i in range(num_requests):
        radar = harness.radar_codes[i % len(harness.radar_codes)]
        plate = f"{i % 90 + 10:02d} BR {i % 999:03d}"
        jobs.append(lambda p=plate, r=radar, i=i: harness.submit(p, r, 60 + (i % 40)))
    return _run_concurrent(harness, jobs, burst_concurrency, "burst",
                            notes=f"all {num_requests} requests dispatched at max concurrency={burst_concurrency}")


def scenario_retry_storm(harness, num_unique, retries_per_request, concurrency):
    """Real-world radar/network retry behavior: the SAME idempotency_key is
    resent multiple times. Expect exactly 1 net-new DB row per unique key,
    the rest classified as idempotent no-ops (radar_passes_duplicate_total)."""
    jobs = []
    for i in range(num_unique):
        plate = f"{i % 90 + 10:02d} RS {i % 999:03d}"
        radar = harness.radar_codes[i % len(harness.radar_codes)]
        key = f"retry-storm-{i}"
        for _ in range(retries_per_request):
            jobs.append(lambda p=plate, r=radar, k=key: harness.submit(p, r, 70, idempotency_key=k))
    report = _run_concurrent(harness, jobs, concurrency, "retry_storm",
                              notes=f"{num_unique} unique events x {retries_per_request} retries each, "
                                    f"same idempotency_key per group")
    expected_rows = num_unique
    report.notes += f" | expected net-new rows={expected_rows}, actual={report.db_rows_delta}"
    return report


def scenario_duplicate_storm(harness, num_groups, group_size, concurrency):
    """The hard concurrency case: `group_size` THREADS race to insert the
    EXACT SAME (plate, radar_code, timestamp) natural key AT THE SAME TIME,
    with no idempotency_key — relying purely on the DB UNIQUE constraint
    (migrations/0006) plus DuplicateEntityException handling to guarantee
    exactly one row survives per group despite the race."""
    base_ts = datetime.now(timezone.utc)
    jobs = []
    for g in range(num_groups):
        plate = f"{g % 90 + 10:02d} DS {g % 999:03d}"
        radar = harness.radar_codes[g % len(harness.radar_codes)]
        ts_iso = (base_ts + timedelta(seconds=g)).isoformat()
        for _ in range(group_size):
            jobs.append(lambda p=plate, r=radar, t=ts_iso: harness.submit(p, r, 75, timestamp=t))
    report = _run_concurrent(harness, jobs, concurrency, "duplicate_storm",
                              notes=f"{num_groups} groups x {group_size} concurrent identical-key racers")
    expected_rows = num_groups
    report.notes += f" | expected net-new rows={expected_rows}, actual={report.db_rows_delta}"
    return report


def scenario_out_of_order_and_delayed(harness, num_requests, concurrency):
    """Timestamps are shuffled across a wide window (out-of-order arrival)
    and some are backdated by minutes (delayed transmission) — verifies
    ingestion tolerates non-monotonic event time without failing."""
    now = datetime.now(timezone.utc)
    offsets_seconds = list(range(num_requests))
    random.Random(1337).shuffle(offsets_seconds)  # deterministic shuffle, still a real race
    jobs = []
    for i, offset in enumerate(offsets_seconds):
        plate = f"{i % 90 + 10:02d} OO {i % 999:03d}"
        radar = harness.radar_codes[i % len(harness.radar_codes)]
        delay_jitter = random.Random(offset).randint(0, 600)  # up to 10 min "late arrival"
        ts_iso = (now - timedelta(seconds=offset + delay_jitter)).isoformat()
        jobs.append(lambda p=plate, r=radar, t=ts_iso: harness.submit(p, r, 65, timestamp=t))
    return _run_concurrent(harness, jobs, concurrency, "out_of_order_and_delayed",
                            notes="timestamps shuffled + up to 10 minutes of simulated transmission delay")


def scenario_pool_exhaustion(db_path, num_requests, concurrency, tiny_pool_size=2):
    """A DELIBERATELY tiny connection pool under high concurrency — exercises
    the real `ConnectionPoolExhaustedException`/retry path (core/database.py)
    instead of just unit-testing it in isolation."""
    harness = LoadTestHarness(db_path, pool_size=tiny_pool_size)
    try:
        harness.bootstrap(num_radars=5)
        jobs = []
        for i in range(num_requests):
            plate = f"{i % 90 + 10:02d} PX {i % 999:03d}"
            radar = harness.radar_codes[i % len(harness.radar_codes)]
            jobs.append(lambda p=plate, r=radar: harness.submit(p, r, 80))
        report = _run_concurrent(harness, jobs, concurrency, "pool_exhaustion_stress",
                                  notes=f"db_pool_size={tiny_pool_size} under concurrency={concurrency} "
                                        f"(deliberately undersized to force real contention)")
        return report
    finally:
        harness.close()


ALL_SCENARIOS = [
    "normal_load", "burst", "retry_storm", "duplicate_storm",
    "out_of_order_and_delayed", "pool_exhaustion_stress",
]


def main():
    # Staging-readiness pass: force UTF-8 stdout/stderr so Azerbaijani
    # status text doesn't crash with UnicodeEncodeError on a Windows
    # console whose active codepage isn't UTF-8 (same fix applied across
    # scripts/backup.py, restore.py, migrate.py, run_worker.py,
    # seed_demo_data.py, verify_backup_restore.py this pass).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", choices=ALL_SCENARIOS, default=None,
                         help="run a single scenario (default: all)")
    parser.add_argument("--all", action="store_true", help="run every scenario (default when --scenario omitted)")
    parser.add_argument("--num-radars", type=int, default=20, help="distinct radar devices to register")
    parser.add_argument("--requests", type=int, default=2000, help="requests for normal_load/burst/out_of_order")
    parser.add_argument("--concurrency", type=int, default=100, help="thread-pool concurrency")
    parser.add_argument("--groups", type=int, default=200, help="unique-event groups for retry/duplicate storms")
    parser.add_argument("--group-size", type=int, default=5, help="repeats per group for retry/duplicate storms")
    parser.add_argument("--json-out", type=str, default=None, help="write JSON report to this path")
    args = parser.parse_args()

    scenarios = [args.scenario] if args.scenario else ALL_SCENARIOS if args.all or not args.scenario else [args.scenario]

    work_dir = Path(tempfile.mkdtemp(prefix="az_radar_load_test_"))
    db_path = work_dir / "load_test.db"
    reports = []
    try:
        print(f"Iş qovluğu: {work_dir}")
        print(f"Ssenarilər: {scenarios}")

        needs_main_harness = any(s != "pool_exhaustion_stress" for s in scenarios)
        harness = None
        if needs_main_harness:
            harness = LoadTestHarness(db_path)
            harness.bootstrap(num_radars=args.num_radars)

        if "normal_load" in scenarios:
            reports.append(scenario_normal_load(harness, args.requests, args.concurrency))
        if "burst" in scenarios:
            reports.append(scenario_burst(harness, args.requests, args.concurrency))
        if "retry_storm" in scenarios:
            reports.append(scenario_retry_storm(harness, args.groups, args.group_size, args.concurrency))
        if "duplicate_storm" in scenarios:
            reports.append(scenario_duplicate_storm(harness, args.groups, args.group_size, args.concurrency))
        if "out_of_order_and_delayed" in scenarios:
            reports.append(scenario_out_of_order_and_delayed(harness, args.requests, args.concurrency))
        if "pool_exhaustion_stress" in scenarios:
            pool_db_path = work_dir / "pool_exhaustion.db"
            reports.append(scenario_pool_exhaustion(pool_db_path, args.requests, args.concurrency))

        if harness is not None:
            harness.close()

        for r in reports:
            r.print_table()

        if args.json_out:
            Path(args.json_out).write_text(
                json.dumps([dataclasses.asdict(r) for r in reports], indent=2),
                encoding="utf-8",
            )
            print(f"\nJSON hesabat yazıldı: {args.json_out}")

        return 0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
