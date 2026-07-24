"""
app/models/entities.py — v5 (Phase 2 §1): Domain Models.

These are ORM-free, "plain" domain models (plain dataclasses) — they
meet a SQL row (`sqlite3.Row`) ONLY at the repository layer
(`Entity.from_row(row)`); the service/business-logic layer NEVER works
with raw `sqlite3.Row`/tuples anymore, ONLY with these typed objects.

Each class's `from_row()` method relies on converting `sqlite3.Row` to
`dict(row)` and having the field names map ONE-TO-ONE onto the SQL
column names (see `core/database.py`: `row_factory = sqlite3.Row`).
"""
import sqlite3
from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, Any, Dict, Optional, Type, TypeVar, overload

# Type-safety hardening pass: `dataclasses.fields()` is typed (in typeshed)
# to accept only `DataclassInstance | type[DataclassInstance]` — but
# `_RowMappedEntity` is a plain mixin, not itself `@dataclass`-decorated
# (only its subclasses are), so it does not structurally satisfy that
# protocol on its own. Declaring it as a (TYPE_CHECKING-only) subclass of
# `DataclassInstance` tells mypy the truth about every real subclass
# (all of which ARE `@dataclass`-decorated and therefore genuinely carry
# `__dataclass_fields__` at runtime) without adding any actual base class
# at runtime (`_RowMappedEntityBase = object` when not type-checking).
if TYPE_CHECKING:
    from _typeshed import DataclassInstance

    _RowMappedEntityBase = DataclassInstance
else:
    _RowMappedEntityBase = object

T = TypeVar("T", bound="_RowMappedEntity")


class _RowMappedEntity(_RowMappedEntityBase):
    # `from_row(None)` genuinely returns `None` at runtime (every call site
    # either already expects `Optional[...]`, e.g. `repo.get_by_id()`, or
    # only ever passes rows from `fetchall()` — which never contain `None`
    # elements). The two-overload form lets mypy track that distinction
    # precisely per call site instead of forcing every caller to re-narrow
    # an `Optional[T]` it can prove is unreachable.
    @overload
    @classmethod
    def from_row(cls: Type[T], row: None) -> None: ...
    @overload
    @classmethod
    def from_row(cls: Type[T], row: sqlite3.Row) -> T: ...

    @classmethod
    def from_row(cls: Type[T], row: Optional[sqlite3.Row]) -> Optional[T]:
        if row is None:
            return None
        row_dict: Dict[str, Any] = dict(row)
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in row_dict.items() if k in known})


@dataclass
class RoadEntity(_RowMappedEntity):
    id: int
    road_code: Optional[str]
    name: str


@dataclass
class RadarEntity(_RowMappedEntity):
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
    active: int = 1
    installed_at: Optional[str] = None

    @property
    def is_operational(self) -> bool:
        return self.status == "ACTIVE" and bool(self.active)


@dataclass
class AdminEntity(_RowMappedEntity):
    username: str
    password_hash: str
    salt: str
    created_at: str
    primary_role_name: Optional[str] = None
    active: int = 1
    last_login: Optional[str] = None
    password_changed_at: str = ""
    failed_attempts: int = 0
    lock_until: Optional[str] = None
    mfa_secret: Optional[str] = None
    mfa_enabled: int = 0
    password_expires_at: Optional[str] = None
    session_count: int = 0
    hash_iterations: int = 100_000  # Phase 2F: see security/hashing.py LEGACY_ITERATIONS

    @property
    def is_locked(self) -> bool:
        return self.lock_until is not None


@dataclass
class LawArticleEntity(_RowMappedEntity):
    code: str
    article_no: str
    description: str
    fine_amount: float
    # `id` is `None` when a fresh amendment is constructed pre-INSERT (the
    # real id is assigned by SQLite's AUTOINCREMENT and only known after
    # `law_repository.amend_transactional()` returns `cur.lastrowid` — see
    # `LawService.amend()`); it is always a real `int` once loaded via
    # `from_row()`. Moved after the no-default fields (dataclass field-
    # ordering rule) — every construction call site in this codebase uses
    # keyword arguments, so this reordering changes no call site.
    id: Optional[int] = None
    penalty_points: int = 0
    effective_from: str = ""
    effective_to: Optional[str] = None
    approved_by: Optional[str] = None
    approved_date: Optional[str] = None
    gazette_number: Optional[str] = None
    source_document: Optional[str] = None
    sha256_checksum: Optional[str] = None
    change_reason: Optional[str] = None
    previous_version_id: Optional[int] = None
    next_version_id: Optional[int] = None


@dataclass
class VehiclePassEntity(_RowMappedEntity):
    id: int
    plate: str
    radar_code: str
    ts: str
    instant_speed: float
    lane_violation: int = 0
    seatbelt_violation: int = 0
    phone_violation: int = 0
    wrong_way_violation: int = 0
    red_light_violation: int = 0
    bus_lane_violation: int = 0
    no_helmet_violation: int = 0
    plate_concealed_violation: int = 0
    photo_path: Optional[str] = None
    ocr_confidence: Optional[float] = None
    camera_temperature: Optional[float] = None
    image_sha256: Optional[str] = None
    video_path: Optional[str] = None
    processing_time_ms: Optional[float] = None
    exposure: Optional[float] = None
    brightness: Optional[float] = None
    ocr_version: Optional[str] = None
    ai_version: Optional[str] = None


@dataclass
class ViolationEntity(_RowMappedEntity):
    plate: str
    violation_type: str
    occurred_at: str
    created_at: str
    # See the same explanation at LawArticleEntity.id: `None` ONLY BEFORE
    # INSERT (see `FineService.create_violation()`) — ALWAYS a real `int`
    # when read from the DB.
    id: Optional[int] = None
    radar_from: Optional[str] = None
    radar_to: Optional[str] = None
    route_path: Optional[str] = None
    distance_km: Optional[float] = None
    duration_sec: Optional[float] = None
    measured_speed: Optional[float] = None
    limit_used: Optional[float] = None
    law_code: Optional[str] = None
    fine_amount: Optional[float] = None
    penalty_points: Optional[int] = None
    is_exempt: int = 0
    photo_path: Optional[str] = None
    status: str = "ACTIVE"
    review_notes: Optional[str] = None
    appeal_reason: Optional[str] = None
    appeal_filed_at: Optional[str] = None
    signature: Optional[str] = None
    hash: Optional[str] = None
    decision: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    cancel_reason: Optional[str] = None


@dataclass
class VehicleEntity(_RowMappedEntity):
    id: int
    vin: str
    current_plate: Optional[str] = None
    make: Optional[str] = None
    model: Optional[str] = None
    manufacture_year: Optional[int] = None
    color: Optional[str] = None
    category: Optional[str] = None
    registered_at: str = ""
    active: int = 1


@dataclass
class VehicleOwnerEntity(_RowMappedEntity):
    id: int
    vehicle_id: int
    owner_name: str
    owner_id_number: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    registered_from: str = ""
    registered_to: Optional[str] = None
    active: int = 1


@dataclass
class WhitelistEntity(_RowMappedEntity):
    plate: str
    reason: Optional[str]
    added_at: str


@dataclass
class SessionEntity(_RowMappedEntity):
    session_id: str
    username: str
    token_hash: str
    created_at: str
    expires_at: str
    refresh_token_hash: Optional[str] = None
    ip: Optional[str] = None
    browser: Optional[str] = None
    device: Optional[str] = None
    refresh_expires_at: Optional[str] = None
    revoked: int = 0
    revoked_at: Optional[str] = None
    last_activity_at: Optional[str] = None
    device_fingerprint: Optional[str] = None
