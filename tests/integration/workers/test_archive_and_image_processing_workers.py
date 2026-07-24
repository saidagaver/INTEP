"""tests/integration/workers/test_archive_and_image_processing_workers.py — Phase 1
audit tapıntısı: `archive_worker` real data YAZMAYAN bir stub idi, `image_
processing_worker` hesabladığı ən yaxşı OCR namizədini YALNIZ LOGLAYIB
ATIRDI (heç yerə yazmırdı). Bu testlər hər ikisinin İNDİ HƏQİQƏTƏN
saxladığını (real fayl / real DB sətri) sübut edir. Handler-lər birbaşa
(`.job_handler(...)`) çağırılır — worker-in növbə/thread mexanizmi artıq
`test_base_worker*.py`-də ayrıca test edilib, burada YALNIZ handler-in
ÖZÜNÜN davranışı yoxlanılır."""
from datetime import datetime

from radar_sistemi.app.models.entities import RadarEntity
from radar_sistemi.app.schemas.dto import PassEventDTO
from radar_sistemi.app.utils.datetime_utils import AZT
from radar_sistemi.app.workers import ArchiveJob, ImageProcessingJob


def test_archive_worker_writes_a_real_record_to_object_storage(container):
    job = ArchiveJob(entity_type="Violation", entity_id=42, photo_path="/photos/r01_7777.jpg")
    container.archive_worker.job_handler(job)

    assert container.object_storage.exists("archive/Violation/42.json") is True
    raw = container.object_storage.get("archive/Violation/42.json")
    assert b"/photos/r01_7777.jpg" in raw


def _create_vehicle_pass(container) -> int:
    container.authorization_service.seed_defaults()
    road_id = container.road_repository.add_road("Test Road")
    container.radar_repository.upsert(RadarEntity(radar_code="RADAR-01", road_id=road_id,
                                                     sequence_no=1, speed_limit=90))
    container.traffic_processing_service.process_pass(
        PassEventDTO(plate="90 QW 321", radar_code="RADAR-01", instant_speed=80,
                     timestamp=datetime(2026, 7, 10, 9, 0, 0, tzinfo=AZT))
    )
    row = container.db.execute(
        "SELECT id FROM VehiclePass WHERE plate = ? ORDER BY id DESC LIMIT 1", ("90 QW 321",)
    ).fetchone()
    return row["id"]


def test_image_processing_worker_persists_ocr_result_not_just_logs_it(container):
    vehicle_pass_id = _create_vehicle_pass(container)

    job = ImageProcessingJob(vehicle_pass_id=vehicle_pass_id, raw_ocr_text="90QW321")
    container.image_processing_worker.job_handler(job)

    row = container.db.execute(
        "SELECT recognized_plate FROM OCRResult WHERE vehicle_pass_id = ?", (vehicle_pass_id,)
    ).fetchone()
    assert row is not None  # ƏVVƏLLƏR bu sətir HEÇ VAXT yaranmırdı (yalnız log)
    assert row["recognized_plate"] == "90 QW 321"
