"""
app/services/traffic_processing_service.py — v5: the fully-orchestrated
form of v4's `speed_engine.process_pass()`.

This is the "Use Case" (Application Service) layer in Clean Architecture
— it WRITES no SQL at all, it ONLY calls repositories/services in the
CORRECT ORDER, within a SINGLE transaction. The LOGIC (items a-f) remains
UNCHANGED from v4 (see the comment below, carried over from the same
explanation in v4):

  a) Instant speed is checked INDEPENDENTLY on every pass.
  b) Average speed (if a previous pass exists) is computed via `AverageSpeedService`.
  c) ONLY ONE speed fine per hop — whichever is larger.
  d) Non-speed AI flags are recorded INDEPENDENTLY every time.
  e) To prevent "freezing," the old cache entry is deleted and a new one written.
  f) In a stale (gap) case, average speed is NOT checked, BUT instant speed IS checked.

NEW (v5): OCR/photo evidence (`EvidenceService`), the radar's OPERATIONAL
status (`RadarService.assert_operational` — a pass from an OFFLINE radar
is REJECTED), and publishing of the `VehiclePassedRadar` event.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Tuple

from ..core.context import RequestContext
from ..core.db_protocol import DatabaseLike
from ..core.events import EventBus
from ..core.logger import get_logger
from ..core.metrics import radar_passes_duplicate_total, radar_passes_processed_total, violations_created_total
from ..events.event_names import VEHICLE_PASSED_RADAR
from ..config.law_data import AI_FLAG_TO_LAW, SPEED_EXCESS_BRACKETS
from ..exceptions import DuplicateEntityException
from ..schemas.dto import PassEventDTO
from ..utils.datetime_utils import now_azt
from .average_speed_service import AverageSpeedService
from .evidence_service import EvidenceService
from .fine_service import FineService
from .radar_service import RadarService

logger = get_logger("services.traffic_processing")


@dataclass
class _VehiclePassRow:
    """A small adapter matching `VehiclePassRepository.insert_pass()` —
    Type-safety hardening pass: previously this was an empty-bodied
    (`pass`) class, with fields filled DYNAMICALLY via `setattr()` (no
    field, including `ts_iso`, was statically declared). The same values,
    in the SAME order — ONLY now in a statically/type-checkable form."""
    plate: str
    radar_code: str
    ts_iso: str
    instant_speed: float
    lane_violation: bool
    seatbelt_violation: bool
    phone_violation: bool
    wrong_way_violation: bool
    red_light_violation: bool
    bus_lane_violation: bool
    no_helmet_violation: bool
    plate_concealed_violation: bool
    photo_path: Optional[str]
    ocr_confidence: Optional[float]
    camera_temperature: Optional[float]
    image_sha256: Optional[str]
    video_path: Optional[str]
    processing_time_ms: Optional[float]
    exposure: Optional[float]
    brightness: Optional[float]
    ocr_version: Optional[str]
    ai_version: Optional[str]


@dataclass
class _SpeedViolationCandidate:
    """Holds the CANDIDATES of items (a)/(b) (instant/average speed) in the
    SAME shape, so that item (c) ("only ONE fine — whichever is larger")
    can directly compare the two. Previously these were ad-hoc `dict`s
    with explicitly heterogeneous value types (`str`/`float`/`None`)."""
    measured_speed: float
    limit_used: float
    radar_from: str
    radar_to: str
    distance_km: float
    duration_sec: float
    route_path: Optional[str]


def law_code_for_speed_excess(excess_kmh: float) -> str:
    for upper_bound, code in SPEED_EXCESS_BRACKETS:
        if excess_kmh <= upper_bound:
            return code
    return SPEED_EXCESS_BRACKETS[-1][1]


class TrafficProcessingService:
    def __init__(self, db: DatabaseLike, vehicle_pass_repository, radar_service: RadarService,
                 average_speed_service: AverageSpeedService, fine_service: FineService,
                 evidence_service: EvidenceService, event_bus: Optional[EventBus] = None):
        self.db = db
        self.vehicle_pass_repository = vehicle_pass_repository
        self.radar_service = radar_service
        self.average_speed_service = average_speed_service
        self.fine_service = fine_service
        self.evidence_service = evidence_service
        self.event_bus = event_bus

    def process_pass(self, event: PassEventDTO) -> None:
        """This is the single, complete logical unit of "processing one
        pass" in the system (see the module comment) — so the
        correlation-ID mechanism (`with_request_context()`) from
        `core/context.py` is activated HERE. Thanks to this, ALL AuditLog
        entries generated while processing this one pass (violation
        creation, evidence metadata, etc.) carry the SAME `request_id` —
        when investigating an issue, the question "ALL audit entries
        belonging to this ONE EVENT" can be answered by querying directly
        on `request_id`.

        IDEMPOTENCY: if this is a REPEATED delivery of the SAME event
        (e.g. a radar network-retry — `ts`/`idempotency_key` collides with
        the UNIQUE index in `migrations/0006`),
        `VehiclePassRepository.insert_pass()` raises
        `DuplicateEntityException`. This is NOT an error — the same
        physical event has ALREADY been FULLY processed (violation/
        evidence/audit have been CREATED), so it is SILENTLY (with only a
        WARNING log) absorbed here as a SUCCESSFUL outcome — allowing the
        caller (radar/edge device) to SAFELY retry."""
        with RequestContext():
            try:
                self._process_pass_impl(event)
                radar_passes_processed_total.inc()
            except DuplicateEntityException:
                logger.warning(
                    f"Duplicate pass (idempotent no-op): plate={event.plate} "
                    f"radar={event.radar_code}"
                )
                radar_passes_duplicate_total.inc()

    def _process_pass_impl(self, event: PassEventDTO) -> None:
        ts = event.timestamp or now_azt()
        ts_iso = ts.isoformat()

        radar = self.radar_service.assert_operational(event.radar_code)
        point_limit = radar.speed_limit

        with self.db.transaction() as conn:
            self._process_atomic(conn, event, ts, ts_iso, point_limit)

        if self.event_bus:
            self.event_bus.publish(VEHICLE_PASSED_RADAR, {
                "plate": event.plate, "radar_code": event.radar_code, "ts": ts_iso,
            })

    def _process_atomic(self, conn, event: PassEventDTO, ts: datetime, ts_iso: str,
                         point_limit: float) -> None:
        row = _VehiclePassRow(
            plate=event.plate, radar_code=event.radar_code, ts_iso=ts_iso,
            instant_speed=event.instant_speed, lane_violation=event.lane_violation,
            seatbelt_violation=event.seatbelt_violation, phone_violation=event.phone_violation,
            wrong_way_violation=event.wrong_way_violation, red_light_violation=event.red_light_violation,
            bus_lane_violation=event.bus_lane_violation, no_helmet_violation=event.no_helmet_violation,
            plate_concealed_violation=event.plate_concealed_violation, photo_path=event.photo_path,
            ocr_confidence=event.ocr_confidence, camera_temperature=event.camera_temperature,
            image_sha256=event.image_sha256, video_path=event.video_path,
            processing_time_ms=event.processing_time_ms, exposure=event.exposure,
            brightness=event.brightness, ocr_version=event.ocr_version, ai_version=event.ai_version,
        )

        vehicle_pass_id = self.vehicle_pass_repository.insert_pass(
            conn, row, idempotency_key=event.idempotency_key,
        )

        if event.ocr_confidence is not None or event.ocr_alternative_readings:
            self.evidence_service.save_ocr_result(
                conn, vehicle_pass_id, event.plate, event.ocr_confidence, event.ocr_alternative_readings,
            )
        if event.image_sha256 or event.photo_file_size_bytes or event.photo_resolution:
            self.evidence_service.save_photo_metadata(
                conn, vehicle_pass_id, event.image_sha256, event.photo_file_size_bytes,
                event.photo_resolution, event.photo_exif_json, event.photo_camera_model,
            )

        # (d) non-speed flags
        for flag_name, (v_type, law_code) in AI_FLAG_TO_LAW.items():
            if getattr(event, flag_name):
                self.fine_service.create_violation(
                    event.plate, v_type, event.radar_code, event.radar_code, 0.0, 0.0, None, None,
                    law_code, event.photo_path, occurred_at=ts,
                )
                # NOTE: this counter increments BEFORE the transaction COMMITs —
                # in rare cases (an unexpected exception in a later step,
                # a ROLLBACK) it may be SLIGHTLY DIFFERENT from the actual DB
                # state. This is a STANDARD, accepted limitation for
                # Prometheus application-level counters (NOT transactionally
                # consistent with the DB) — the EXACT source of truth for
                # auditing is ALWAYS the `Violation` table itself; this
                # counter is ONLY for monitoring.
                violations_created_total.labels(violation_type=v_type).inc()

        # (a) instant speed candidate
        instant_candidate: Optional[_SpeedViolationCandidate] = None
        if event.instant_speed > point_limit:
            instant_candidate = _SpeedViolationCandidate(
                measured_speed=event.instant_speed, limit_used=point_limit,
                radar_from=event.radar_code, radar_to=event.radar_code,
                distance_km=0.0, duration_sec=0.0, route_path=None,
            )

        # (b) average speed candidate
        avg_candidate: Optional[_SpeedViolationCandidate] = None
        prev = self.vehicle_pass_repository.get_pending(conn, event.plate)
        if prev:
            prev_radar, prev_ts_iso = prev
            result = self.average_speed_service.evaluate(conn, event.plate, prev_radar, prev_ts_iso,
                                                            event.radar_code, ts, ts_iso)
            if result:
                avg_candidate = _SpeedViolationCandidate(
                    measured_speed=result.measured_speed, limit_used=result.limit_used,
                    radar_from=result.radar_from, radar_to=result.radar_to,
                    distance_km=result.distance_km, duration_sec=result.duration_sec,
                    route_path=result.route_path,
                )
            # (e) prevent "freezing"
            self.vehicle_pass_repository.delete_pending(conn, event.plate)

        # (c) only ONE speed fine — whichever is larger. `chosen`/`v_type`
        # are stored TOGETHER in a SINGLE Optional variable (a tuple pair)
        # so that the `if chosen_pair:` below narrows BOTH to non-None
        # simultaneously (DEPENDENTLY on each other) — if these were two
        # SEPARATE variables (`chosen`/`v_type`), mypy would not be able
        # to track that they are non-None TOGETHER (see `create_violation`'s
        # `violation_type: str` argument, which does NOT accept Optional).
        chosen_pair: Optional[Tuple[_SpeedViolationCandidate, str]] = None
        if instant_candidate and avg_candidate:
            if instant_candidate.measured_speed > avg_candidate.measured_speed:
                chosen_pair = (instant_candidate, "instant_speed")
            else:
                chosen_pair = (avg_candidate, "avg_speed")
        elif instant_candidate:
            chosen_pair = (instant_candidate, "instant_speed")
        elif avg_candidate:
            chosen_pair = (avg_candidate, "avg_speed")

        if chosen_pair:
            chosen, v_type = chosen_pair
            excess = chosen.measured_speed - chosen.limit_used
            law_code = law_code_for_speed_excess(excess)
            self.fine_service.create_violation(
                event.plate, v_type, chosen.radar_from, chosen.radar_to, chosen.distance_km,
                chosen.duration_sec, chosen.measured_speed, chosen.limit_used, law_code,
                event.photo_path if v_type == "instant_speed" else None, occurred_at=ts,
                route_path=chosen.route_path,
            )
            violations_created_total.labels(violation_type=v_type).inc()

        # (e) the new pass as a NEW cache entry
        self.vehicle_pass_repository.upsert_pending(conn, event.plate, event.radar_code, ts_iso,
                                                       event.photo_path, event.instant_speed)
