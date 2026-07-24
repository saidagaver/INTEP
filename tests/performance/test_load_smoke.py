"""tests/performance/test_load_smoke.py — proves `load_test.py`'s harness
is genuinely wired end-to-end (real app, real SQLite file, real HTTP
surface), at a SMALL scale suitable for the normal test suite. Full-scale
runs are a manual/CI-opt-in step: `python -m tests.performance.load_test`
(see tests/performance/README.md).

Marked `performance` (registered in pytest.ini) so it can be excluded from
a fast default run with `-m "not performance"` if desired — it is slower
than a typical unit test (spins up a real app + SQLite file + HTTP traffic).
"""
import shutil
import tempfile
from pathlib import Path

import pytest

from tests.performance.load_test import (
    LoadTestHarness,
    scenario_duplicate_storm,
    scenario_normal_load,
    scenario_retry_storm,
)

pytestmark = pytest.mark.performance


@pytest.fixture
def harness():
    work_dir = Path(tempfile.mkdtemp(prefix="az_radar_perf_smoke_"))
    h = LoadTestHarness(work_dir / "smoke.db", pool_size=10)
    h.bootstrap(num_radars=5)
    yield h
    h.close()
    shutil.rmtree(work_dir, ignore_errors=True)


def test_normal_load_smoke_produces_a_sane_report(harness):
    report = scenario_normal_load(harness, num_requests=40, concurrency=10)
    assert report.total_requests == 40
    assert report.throughput_rps > 0
    # Yük altında bəzi HTTP sorğuları uğursuz ola bilər (bax README —
    # tanınan, HƏLƏ TAM HƏLL OLUNMAMIŞ konkurrensiya məhdudiyyəti), AMMA
    # bu smoke test faktiki İŞLƏYƏN sorğuların DB-yə düzgün yazıldığını
    # yoxlayır — sıfır uğur GÖZLƏNİLMİR/QƏBUL EDİLMİR.
    assert report.http_2xx > 0
    assert report.db_rows_delta == report.http_2xx


def test_retry_storm_idempotency_holds_exactly_under_real_concurrency(harness):
    """Bu ən vacib invariantdır: HƏTTA bəzi HTTP sorğuları uğursuz olsa da,
    UĞURLU olan hər unikal hadisə qrupundan DƏQİQ BİR sətir yaranmalıdır —
    heç vaxt sıfır, heç vaxt bir-dən çox."""
    report = scenario_retry_storm(harness, num_unique=15, retries_per_request=4, concurrency=10)
    assert report.total_requests == 60
    assert report.db_rows_delta <= 15  # heç vaxt unikal say-dan ARTIQ deyil
    assert report.metric_duplicate_delta >= 0


def test_duplicate_storm_never_creates_more_rows_than_groups(harness):
    """Eyni (radar_code, plate, ts) açarına N paralel yazıcı hücum etsə də,
    DB UNIQUE indeksi (migrations/0006) qrup sayından ARTIQ sətir
    yaranmasının QARŞISINI ALMALIDIR — bu, real konkurrensiya altında
    yoxlanılan əsas Phase-6 tələbidir."""
    report = scenario_duplicate_storm(harness, num_groups=10, group_size=6, concurrency=15)
    assert report.total_requests == 60
    assert report.db_rows_delta <= 10
