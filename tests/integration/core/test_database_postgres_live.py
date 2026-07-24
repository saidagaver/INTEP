"""tests/integration/core/test_database_postgres_live.py — REAL PostgreSQL
integration validation (see `docker-compose.postgres.yml`,
`docs/postgres-migration.md`).

DIFFERENCE from `test_database_postgres.py`: that file replaces
`psycopg2.pool.ThreadedConnectionPool` with a FAKE pool — it only verifies
the adapter's OWN Python logic, not real PostgreSQL protocol behavior
(locking/MVCC/DDL/triggers/SQLSTATE). This file uses NO mocks or fakes —
when the `RADAR_POSTGRES_TEST_DSN` environment variable is supplied, it
runs against a REAL, dockerized PostgreSQL instance:

    docker compose -f docker-compose.yml -f docker-compose.postgres.yml up -d postgres
    RADAR_POSTGRES_TEST_DSN=postgresql://radar:radar_dev_password_change_me@localhost:5432/radar \\
        pytest tests/integration/core/test_database_postgres_live.py -v

If it is not supplied, every test in this module is SKIPPED (otherwise
running the default `pytest tests/` would REQUIRE a real PostgreSQL
server).

DESIGN NOTE (IMPORTANT — why this file does NOT use the shared `container`
fixture in `tests/conftest.py`): that fixture assumes a FRESH, fully
ISOLATED `:memory:` SQLite database for EVERY test (the `:memory:`
special-case branch of `Database.__init__`). A real PostgreSQL instance is
instead a SINGLE, SHARED, PERSISTENT server — every `build_container()`
call connects to the SAME database. Because of this, EVERY test in this
file generates its OWN random/UUID-based unique identifiers (plate/
road_code/username, etc.) so that neither the tests within this file, nor
future re-runs, collide with each other — it does NOT rely on the
"every test gets its own isolated database" assumption (see
`tests/security/test_security_hardening.py` and others — not present in
this file — which rely on exactly that assumption and are documented as
failing when run concurrently against a shared PostgreSQL instance; see
`docs/postgres-migration.md`)."""
import os
import random
import string
import threading
import uuid

import pytest

RADAR_POSTGRES_TEST_DSN = os.environ.get("RADAR_POSTGRES_TEST_DSN")

pytestmark = pytest.mark.skipif(
    not RADAR_POSTGRES_TEST_DSN,
    reason=(
        "RADAR_POSTGRES_TEST_DSN is not set — real PostgreSQL integration tests are "
        "SKIPPED (see docker-compose.postgres.yml and this module's docstring)."
    ),
)


def _unique_plate() -> str:
    """AZ plate format (see validators/country_profiles/az.py): 2 digits +
    1-2 letters + 2-3 digits. Collision probability is practically zero
    for test purposes (~67M combinations)."""
    return (
        f"{random.randint(10, 99)} "
        f"{''.join(random.choices(string.ascii_uppercase, k=2))} "
        f"{random.randint(100, 999)}"
    )


def _unique_code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


@pytest.fixture
def pg_container(monkeypatch):
    """Real Postgres-ə qoşulan, HƏQİQİ bir `Container` — bax modul
    şərhi, niyə paylaşılan `conftest.py: container` fixture-u ƏVƏZİNƏ
    BURADA ayrıca qurulur. `get_settings()`-in prosesə-məxsus `@lru_cache`-
    i test ƏVVƏLİ/SONRASI TƏMİZLƏNİR ki, bu faylın Postgres-yönümlü
    mühiti başqa testlərə SIZMASIN (`monkeypatch` env dəyişənlərini testin
    sonunda avtomatik özü qaytarır)."""
    from radar_sistemi.app.config.settings import get_settings

    monkeypatch.setenv("RADAR_ENV", "testing")
    monkeypatch.setenv("RADAR_DB_BACKEND", "postgres")
    monkeypatch.setenv("RADAR_POSTGRES_DSN", RADAR_POSTGRES_TEST_DSN)
    monkeypatch.setenv("RADAR_TOKEN_SIGNING_KEY", "test-signing-key-not-for-production")
    get_settings.cache_clear()

    from radar_sistemi.app.composition_root import build_container

    container = build_container()
    yield container
    container.db.close()
    get_settings.cache_clear()


# --- 1. Bağlantı + sxem/miqrasiya bootstrap ---

def test_real_connection_and_schema_are_bootstrapped(pg_container):
    from radar_sistemi.app.core.database_postgres import PostgresDatabase

    assert isinstance(pg_container.db, PostgresDatabase)
    row = pg_container.db.execute(
        "SELECT COUNT(*) AS c FROM information_schema.tables WHERE table_schema = 'public'"
    ).fetchone()
    assert row["c"] >= 56  # bax schema.sql başlığı: "56 cədvəl"


def test_expected_tables_exist(pg_container):
    for table in ("road", "radar", "vehiclepass", "violation", "admin", "auditlog"):
        row = pg_container.db.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = ?",
            (table,),
        ).fetchone()
        assert row is not None, f"cədvəl tapılmadı: {table}"


# --- 2. CRUD (repository qatı üzərindən) ---

def test_crud_roundtrip_via_road_and_radar_repository(pg_container):
    road_code = _unique_code("ROAD")
    road_id = pg_container.road_repository.add_road(f"Live-Test-Road-{road_code}", road_code=road_code)
    assert road_id is not None and road_id > 0  # RETURNING id-nin real dəyəri

    fetched = pg_container.road_repository.get_by_id(road_id)
    assert fetched.id == road_id
    assert fetched.road_code == road_code

    from radar_sistemi.app.models.entities import RadarEntity
    radar_code = _unique_code("RADAR")
    pg_container.radar_repository.upsert(
        RadarEntity(radar_code=radar_code, road_id=road_id, sequence_no=1, speed_limit=90)
    )
    radar = pg_container.radar_repository.get_by_code(radar_code)
    assert radar.speed_limit == 90
    assert radar.is_operational is True

    # UPDATE (upsert ON CONFLICT DO UPDATE yolu)
    pg_container.radar_repository.upsert(
        RadarEntity(radar_code=radar_code, road_id=road_id, sequence_no=1, speed_limit=70)
    )
    updated = pg_container.radar_repository.get_by_code(radar_code)
    assert updated.speed_limit == 70  # YENİLƏNİB, yeni sətir YARADILMAYIB

    only_one = pg_container.db.execute(
        "SELECT COUNT(*) AS c FROM Radar WHERE radar_code = ?", (radar_code,)
    ).fetchone()
    assert only_one["c"] == 1


# --- 3. Tranzaksiyalar: commit/rollback ---

def test_transaction_commits(pg_container):
    road_code = _unique_code("TXCOMMIT")
    with pg_container.db.transaction() as conn:
        conn.execute("INSERT INTO Road (road_code, name) VALUES (?, ?)", (road_code, "TX Commit"))
    row = pg_container.db.execute("SELECT 1 FROM Road WHERE road_code = ?", (road_code,)).fetchone()
    assert row is not None


def test_transaction_rolls_back_on_exception(pg_container):
    road_code = _unique_code("TXROLLBACK")

    class _Boom(Exception):
        pass

    with pytest.raises(_Boom):
        with pg_container.db.transaction() as conn:
            conn.execute("INSERT INTO Road (road_code, name) VALUES (?, ?)", (road_code, "TX Rollback"))
            raise _Boom()

    row = pg_container.db.execute("SELECT 1 FROM Road WHERE road_code = ?", (road_code,)).fetchone()
    assert row is None  # HEÇ VAXT commit olunmayıb


def test_nested_transaction_savepoint_partial_rollback(pg_container):
    """Production-hardening pass (Phase 6, `database.py`-nin SQLite
    analoqu ilə EYNİ semantika): daxili (nested) `transaction()` bloku
    öz SAVEPOINT-ini alır — o bloк istisna atarsa YALNIZ onun yazıları
    geri qaytarılır, XARİCİ tranzaksiyanın ƏVVƏLKİ yazıları SAĞLAM qalır."""
    outer_code = _unique_code("SPOUTER")
    inner_code = _unique_code("SPINNER")

    class _Boom(Exception):
        pass

    with pg_container.db.transaction() as outer_conn:
        outer_conn.execute("INSERT INTO Road (road_code, name) VALUES (?, ?)", (outer_code, "SP Outer"))
        with pytest.raises(_Boom):
            with pg_container.db.transaction() as inner_conn:
                assert inner_conn is outer_conn  # eyni bağlantı paylaşılır
                inner_conn.execute("INSERT INTO Road (road_code, name) VALUES (?, ?)", (inner_code, "SP Inner"))
                raise _Boom()
        # xarici blok davam edir, yuxarıdakı istisna udulub (SAVEPOINT ROLLBACK artıq baş verib)

    outer_row = pg_container.db.execute("SELECT 1 FROM Road WHERE road_code = ?", (outer_code,)).fetchone()
    inner_row = pg_container.db.execute("SELECT 1 FROM Road WHERE road_code = ?", (inner_code,)).fetchone()
    assert outer_row is not None  # xarici yazı COMMIT olunub
    assert inner_row is None  # daxili yazı SAVEPOINT ROLLBACK ilə geri qaytarılıb


# --- 4. Konkurrensiya ---

def test_concurrent_writes_from_multiple_threads_all_persist(pg_container):
    """`ThreadedConnectionPool` HƏQİQƏTƏN çox-axınlı yükə tab gətirirmi —
    saxta pool-un YOXLAYA BİLMƏDİYİ bir şey (bax `test_database_postgres.
    py`-nin öz DÜRÜSTLÜK BƏYANATI)."""
    codes = [_unique_code(f"CONC{i}") for i in range(20)]
    errors = []

    def _insert(code: str) -> None:
        try:
            pg_container.db.execute("INSERT INTO Road (road_code, name) VALUES (?, ?)", (code, "Concurrent"))
        except Exception as exc:  # noqa: BLE001 - nəticəni ƏSAS axına DAŞIMAQ üçün udulur
            errors.append(exc)

    threads = [threading.Thread(target=_insert, args=(c,)) for c in codes]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert errors == []
    placeholders = ", ".join("?" for _ in codes)
    count = pg_container.db.execute(
        f"SELECT COUNT(*) AS c FROM Road WHERE road_code IN ({placeholders})", tuple(codes)
    ).fetchone()
    assert count["c"] == len(codes)


def test_bootstrap_advisory_lock_serializes_concurrent_callers(pg_container):
    """Real Docker Compose sınağında canlı aşkarlanan bir yarışın (bax
    `core/migrator_postgres.py: bootstrap_if_empty`-in modul-səviyyəli
    şərhi — `app`/`worker` konteynerləri BOŞ bir bazaya qarşı EYNİ ANDA
    başlayanda `UniqueViolation` ilə çökürdü) reqressiya testi. Sxem artıq
    bootstrap edilib (bu fixture-un ÖZÜ bunu tələb edir), ona görə burada
    ADVISORY LOCK-un ÖZÜNÜ (bootstrap-un TAM axınını YOX, sxem artıq
    doludur) iki ayrı bağlantıda İKİ DƏFƏ ardıcıl al/burax edərək onun
    HƏQİQƏTƏN serializasiya etdiyini sübut edirik."""
    from radar_sistemi.app.core.migrator_postgres import _BOOTSTRAP_ADVISORY_LOCK_ID

    results = []

    def _acquire_and_release():
        with pg_container.db.get_connection() as conn:
            conn.execute(f"SELECT pg_advisory_lock({_BOOTSTRAP_ADVISORY_LOCK_ID})")
            results.append("acquired")
            conn.execute(f"SELECT pg_advisory_unlock({_BOOTSTRAP_ADVISORY_LOCK_ID})")
            results.append("released")

    t1 = threading.Thread(target=_acquire_and_release)
    t2 = threading.Thread(target=_acquire_and_release)
    t1.start()
    t1.join(timeout=10)
    t2.start()
    t2.join(timeout=10)

    assert results == ["acquired", "released", "acquired", "released"]


# --- 5. Real biznes axını: dublikat VehiclePass idempotentliyi ---
# (bax database_postgres.py: `_reraise_as_sqlite_integrity_error_if_
# applicable` — real Postgres-ə qarşı sınaqda TAPILIB DÜZƏLDİLƏN, bu
# faylın YARADILMASINA BİLAVASİTƏ səbəb olan konkret baq).

def test_duplicate_vehicle_pass_is_idempotent_no_op_not_a_crash(pg_container):
    from datetime import datetime, timedelta, timezone

    from radar_sistemi.app.config.law_data import SEED_LAW_ARTICLES
    from radar_sistemi.app.models.entities import RadarEntity
    from radar_sistemi.app.schemas.dto import PassEventDTO

    # `create_violation()` `law_service.get_effective()`-i çağırır — real
    # bir qanun sətri OLMADAN (bu Postgres bazası, SQLite-dan fərqli
    # olaraq, `main.py`-in demo seed-i İLƏ ƏVVƏLCƏDƏN doldurulmayıb)
    # `NoApplicableLawException` atardı, dedup-un ÖZÜNÜ yoxlamazdan ƏVVƏL.
    for code, article_no, desc, fine, points in SEED_LAW_ARTICLES:
        pg_container.law_service.seed_if_absent(code, article_no, desc, fine, points, "2020-01-01T00:00:00+04:00")

    road_id = pg_container.road_repository.add_road(f"Live-Dedup-Road-{_unique_code('R')}")
    radar_code = _unique_code("DEDUPRADAR")
    pg_container.radar_repository.upsert(
        RadarEntity(radar_code=radar_code, road_id=road_id, sequence_no=1, speed_limit=90)
    )
    plate = _unique_plate()
    idempotency_key = _unique_code("EVT")
    AZT = timezone(timedelta(hours=4))
    ts = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)

    event = PassEventDTO(plate=plate, radar_code=radar_code, instant_speed=110,
                          timestamp=ts, idempotency_key=idempotency_key)
    pg_container.traffic_processing_service.process_pass(event)
    # EYNİ idempotency_key ilə TƏKRAR göndəriş — DuplicateEntityException
    # tutulub SƏSSİZCƏ udulmalıdır (bax TrafficProcessingService.process_pass),
    # XAM `psycopg2.errors.UniqueViolation`/`TransactionException` YOX.
    pg_container.traffic_processing_service.process_pass(event)

    count = pg_container.db.execute(
        "SELECT COUNT(*) AS c FROM VehiclePass WHERE plate = ? AND radar_code = ?", (plate, radar_code)
    ).fetchone()
    assert count["c"] == 1  # ikinci cəhd YENİ sətir YARATMAYIB
