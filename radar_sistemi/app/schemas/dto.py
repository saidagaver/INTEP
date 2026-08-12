"""
app/schemas/dto.py — input (request-shaped) data-transfer objects.

Models (`app/models`) represent a row that ALREADY EXISTS; Schemas, on
the other hand, are used for INGESTING NEW data — validation lives here
so that by the time data REACHES the service layer it is already CLEAN
(service methods do not need to worry about dirty input).

This is the current form of `PassEvent` (originally in
`radar_sistemi/speed_engine.py`) — the LOGIC is identical
(`__post_init__` normalizes the plate), it now uses
`app/validators`.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from ..validators.plate import normalize_plate
from ..validators.speed import validate_speed
from ..validators.timestamp import validate_timestamp


@dataclass
class PassEventDTO:
    plate: str
    radar_code: str
    instant_speed: float
    timestamp: Optional[datetime] = None
    idempotency_key: Optional[str] = None
    photo_path: Optional[str] = None
    lane_violation: bool = False
    seatbelt_violation: bool = False
    phone_violation: bool = False
    wrong_way_violation: bool = False
    red_light_violation: bool = False
    bus_lane_violation: bool = False
    no_helmet_violation: bool = False
    plate_concealed_violation: bool = False
    ocr_confidence: Optional[float] = None
    camera_temperature: Optional[float] = None
    image_sha256: Optional[str] = None
    video_path: Optional[str] = None
    processing_time_ms: Optional[float] = None
    exposure: Optional[float] = None
    brightness: Optional[float] = None
    ocr_version: Optional[str] = None
    ai_version: Optional[str] = None
    ocr_alternative_readings: Optional[List[str]] = None
    photo_file_size_bytes: Optional[int] = None
    photo_resolution: Optional[str] = None
    photo_exif_json: Optional[str] = None
    photo_camera_model: Optional[str] = None
    photo_mime_type: Optional[str] = None

    def __post_init__(self):
        self.plate = normalize_plate(self.plate)
        validate_speed(self.instant_speed)
        if self.timestamp is not None:
            # `validate_timestamp` (enforcing
            # timezone-awareness + rejecting a future time offset of >5
            # minutes) had been WRITTEN, BUT was NEVER CALLED anywhere in
            # the ingestion path — a naive/aware datetime mismatch could
            # blow up as a `TypeError` in `AverageSpeedService` and abort
            # the entire transaction. Now this is caught at the earliest
            # possible point (when the DTO is created).
            self.timestamp = validate_timestamp(self.timestamp)
        if self.photo_mime_type is not None or self.photo_file_size_bytes is not None:
            # MIME/size validation.
            from ..validators.file_security import validate_photo_upload
            validate_photo_upload(
                self.photo_mime_type or "image/jpeg",
                self.photo_file_size_bytes or 1,
            )


@dataclass
class LawAmendmentDTO:
    code: str
    article_no: str
    description: str
    fine_amount: float
    penalty_points: int
    effective_from: str
    approved_by: Optional[str] = None
    approved_date: Optional[str] = None
    gazette_number: Optional[str] = None
    source_document: Optional[str] = None
    change_reason: Optional[str] = None

    def __post_init__(self):
        if self.fine_amount < 0:
            raise ValueError("fine_amount must not be negative")
        if self.penalty_points < 0:
            raise ValueError("penalty_points must not be negative")


@dataclass
class RadarRegistrationDTO:
    radar_code: str
    road_id: int
    sequence_no: int
    speed_limit: float
    lat: Optional[float] = None
    lon: Optional[float] = None
    status: str = "ACTIVE"
    camera_model: Optional[str] = None
    firmware: Optional[str] = None
    serial_number: Optional[str] = None
    gps_accuracy: Optional[float] = None
    direction: Optional[int] = None
    calibration_date: Optional[str] = None
    last_service: Optional[str] = None
    active: bool = True
    installed_at: Optional[str] = None

    def __post_init__(self):
        from ..validators.gps import validate_gps
        from ..validators.radar_code import validate_radar_code
        self.radar_code = validate_radar_code(self.radar_code)
        validate_gps(self.lat, self.lon)
        if self.speed_limit <= 0:
            raise ValueError("speed_limit must be positive")


@dataclass
class VehicleRegistrationDTO:
    vin: str
    current_plate: Optional[str] = None
    make: Optional[str] = None
    model: Optional[str] = None
    manufacture_year: Optional[int] = None
    color: Optional[str] = None
    category: Optional[str] = None

    def __post_init__(self):
        from ..validators.vin import validate_vin
        self.vin = validate_vin(self.vin)
        if self.current_plate:
            self.current_plate = normalize_plate(self.current_plate)
