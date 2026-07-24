"""
tests/integration/services/test_traffic_processing_service.py — İnteqrasiya testi:
tam `process_pass()` axını (repository + service qatlarının BİRGƏ işləməsi).
Ssenarilər v3/v4-dəki main.py demo ssenariləri ilə EYNİDİR (davamlılıq).
"""
from datetime import datetime, timedelta

import pytest

from radar_sistemi.app.exceptions import RadarOfflineException
from radar_sistemi.app.models.entities import RadarEntity
from radar_sistemi.app.schemas.dto import PassEventDTO
from radar_sistemi.app.utils.datetime_utils import AZT


@pytest.fixture
def seeded(container):
    from radar_sistemi.app.config.law_data import SEED_LAW_ARTICLES

    container.authorization_service.seed_defaults()
    for code, article_no, desc, fine, points in SEED_LAW_ARTICLES:
        container.law_service.seed_if_absent(code, article_no, desc, fine, points, "2020-01-01T00:00:00+04:00")

    road_id = container.road_repository.add_road("Test Road")
    container.radar_repository.upsert(RadarEntity(radar_code="RADAR-01", road_id=road_id, sequence_no=1, speed_limit=90))
    container.radar_repository.upsert(RadarEntity(radar_code="RADAR-02", road_id=road_id, sequence_no=2, speed_limit=70))
    container.road_repository.add_segment("RADAR-01", "RADAR-02", parts=[(12, 90)])
    return container


def test_instant_speed_violation_created(seeded):
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110, timestamp=t0)
    )
    violations = seeded.violation_repository.list_by_plate("90 QW 321")
    assert len(violations) == 1
    assert violations[0].violation_type == "instant_speed"


def test_average_speed_violation_created_across_two_radars(seeded):
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    t1 = t0 + timedelta(minutes=6)
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="77 XY 777", radar_code="RADAR-01", instant_speed=85, timestamp=t0)
    )
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="77 XY 777", radar_code="RADAR-02", instant_speed=65, timestamp=t1)
    )
    violations = seeded.violation_repository.list_by_plate("77 XY 777")
    assert any(v.violation_type == "avg_speed" for v in violations)


def test_only_one_speed_fine_per_hop_picks_larger(seeded):
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    t1 = t0 + timedelta(minutes=24)  # aralıq uzun -> orta sürət aşağı
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="33 EF 111", radar_code="RADAR-01", instant_speed=80, timestamp=t0)
    )
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="33 EF 111", radar_code="RADAR-02", instant_speed=140, timestamp=t1)
    )
    speed_violations = [v for v in seeded.violation_repository.list_by_plate("33 EF 111")
                         if v.violation_type in ("instant_speed", "avg_speed")]
    assert len(speed_violations) == 1
    assert speed_violations[0].violation_type == "instant_speed"  # 140 > orta sürət


def test_ai_flag_violation_independent_of_speed(seeded):
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="15 PH 001", radar_code="RADAR-01", instant_speed=50, timestamp=t0,
                     phone_violation=True)
    )
    violations = seeded.violation_repository.list_by_plate("15 PH 001")
    assert any(v.violation_type == "phone" for v in violations)
    assert not any(v.violation_type == "instant_speed" for v in violations)  # limit aşılmayıb


def test_whitelisted_plate_gets_zero_fine(seeded):
    seeded.authentication_service.create_admin(None, "wl.admin", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    seeded.whitelist_service.add("wl.admin", "10 AA 001", "dövlət nişanı")

    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="10 AA 001", radar_code="RADAR-01", instant_speed=130, timestamp=t0)
    )
    violations = seeded.violation_repository.list_by_plate("10 AA 001")
    assert len(violations) == 1
    assert violations[0].is_exempt == 1
    assert violations[0].fine_amount == 0.0


def test_offline_radar_rejects_pass(seeded):
    seeded.radar_repository.update_status("RADAR-01", "OFFLINE")
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    with pytest.raises(RadarOfflineException):
        seeded.traffic_processing_service.process_pass(
            PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110, timestamp=t0)
        )


def test_process_pass_tags_all_audit_entries_with_same_correlation_id(seeded):
    """Phase 2 (P2, Observability): `process_pass()` artıq `core/context.py`-
    dəki (əvvəllər YAZILMIŞ AMMA HEÇ YERDƏ İSTİFADƏ OLUNMAYAN) correlation-ID
    mexanizmini aktivləşdirir — bu TEK çağırış zamanı yaranan BÜTÜN AuditLog
    qeydləri EYNİ `request_id`-ni daşımalıdır ki, sonradan "bu HADİSƏYƏ aid
    olan bütün audit qeydləri" sualı birbaşa sorğulana bilsin."""
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110, timestamp=t0)
    )
    rows = seeded.db.execute(
        "SELECT DISTINCT request_id FROM AuditLog WHERE details LIKE '%90 QW 321%'"
    ).fetchall()
    assert len(rows) == 1  # bu bir keçidə aid BÜTÜN audit qeydləri EYNİ request_id daşıyır
    assert rows[0]["request_id"] is not None
    assert rows[0]["request_id"].startswith("req_")


def test_two_separate_process_pass_calls_get_different_correlation_ids(seeded):
    """İKİ AYRI `process_pass()` çağırışı — hətta EYNİ nömrə üçün belə —
    FƏRQLİ `request_id` almalıdır, çünki onlar İKİ AYRI, MÜSTƏQİL hadisədir."""
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    t1 = datetime(2026, 7, 10, 10, 0, 0, tzinfo=AZT)
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110, timestamp=t0)
    )
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=115, timestamp=t1)
    )
    rows = seeded.db.execute(
        "SELECT request_id, ts FROM AuditLog WHERE details LIKE '%90 QW 321%' ORDER BY id"
    ).fetchall()
    request_ids = {r["request_id"] for r in rows}
    assert len(request_ids) == 2  # iki AYRI hadisə, iki AYRI korrelyasiya ID-si


def test_retried_pass_transmission_does_not_create_duplicate_violation(seeded):
    """Phase 1 audit tapıntısı: `VehiclePass`-da dedup açarı olmadığı üçün
    təkrarlanan radar ötürməsi (məs. şəbəkə timeout-undan sonra retry) EYNİ
    ani-sürət pozuntusunu İKİNCİ dəfə yaradırdı. `migrations/0006`-dakı
    `(radar_code, plate, ts)` UNIQUE indeksi + `TrafficProcessingService.
    process_pass()`-dəki idempotent-udma İNDİ bunun qarşısını alır."""
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    event = PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110, timestamp=t0)

    seeded.traffic_processing_service.process_pass(event)
    seeded.traffic_processing_service.process_pass(event)  # EYNİ hadisənin TƏKRARI (retry)

    passes = seeded.db.execute(
        "SELECT COUNT(*) AS c FROM VehiclePass WHERE plate = ?", ("90 QW 321",)
    ).fetchone()
    assert passes["c"] == 1  # ikinci cəhd YENİ sətir YARATMAYIB

    violations = seeded.violation_repository.list_by_plate("90 QW 321")
    assert len(violations) == 1  # TƏKRAR pozuntu YARADILMAYIB


def test_idempotency_key_dedups_even_with_different_reported_timestamp(seeded):
    """`idempotency_key` çağıran tərəfin öz hadisə İD-sidir — radar saatı
    təkrar ötürmə arasında (məs. GPS-sinxronizasiya) bir qədər dəyişsə BELƏ,
    EYNİ `idempotency_key` ilə göndərilən ikinci hadisə dedup edilməlidir."""
    t0 = datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT)
    t0_retry = t0 + timedelta(seconds=2)  # radar saatı bir qədər dəyişib

    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110,
                     timestamp=t0, idempotency_key="evt-001")
    )
    seeded.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=110,
                     timestamp=t0_retry, idempotency_key="evt-001")
    )

    passes = seeded.db.execute(
        "SELECT COUNT(*) AS c FROM VehiclePass WHERE plate = ?", ("90 QW 321",)
    ).fetchone()
    assert passes["c"] == 1
