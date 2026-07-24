"""
app/models/national_entities.py — v5.2 ("Additions" document): domain
models related to the VOLUME I-IV software. Kept separate from the
existing `entities.py` so that the core (radar-enforcement) domain is
not mixed together with the "national platform" additions — both use
the same `_RowMappedEntity` base.
"""
from dataclasses import dataclass
from typing import Optional

from .entities import _RowMappedEntity


@dataclass
class CameraEntity(_RowMappedEntity):
    camera_code: str
    road_id: Optional[int] = None
    radar_code: Optional[str] = None
    purpose: str = "ANPR"
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    firmware: Optional[str] = None
    ip_address: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    status: str = "ACTIVE"
    active: int = 1
    installed_at: Optional[str] = None

    @property
    def is_operational(self) -> bool:
        return self.status == "ACTIVE" and bool(self.active)


@dataclass
class CVDetectionEventEntity(_RowMappedEntity):
    id: int
    camera_code: str
    event_type: str
    confidence: float
    detected_at: str
    evidence_hash: str
    plate_candidate: Optional[str] = None
    ai_model_id: Optional[int] = None
    status: str = "PENDING_REVIEW"
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    review_decision: Optional[str] = None
    supervisor_approved_by: Optional[str] = None
    supervisor_approved_at: Optional[str] = None
    violation_id: Optional[int] = None


@dataclass
class AIModelEntity(_RowMappedEntity):
    id: int
    name: str
    version: str
    category: str
    registered_by: str
    registered_at: str
    status: str = "REGISTERED"
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    deployed_at: Optional[str] = None
    retired_at: Optional[str] = None
    notes: Optional[str] = None


@dataclass
class IncidentEntity(_RowMappedEntity):
    id: int
    title: str
    category: str
    priority: str
    detected_at: str
    status: str = "DETECTED"
    source_component: Optional[str] = None
    assigned_to: Optional[str] = None
    classified_at: Optional[str] = None
    assigned_at: Optional[str] = None
    response_started_at: Optional[str] = None
    resolved_at: Optional[str] = None
    reviewed_at: Optional[str] = None
    root_cause: Optional[str] = None


@dataclass
class OperationalCommandEntity(_RowMappedEntity):
    id: int
    command_type: str
    target: str
    requested_by: str
    requested_at: str
    status: str = "REQUESTED"
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    executed_at: Optional[str] = None
    result: Optional[str] = None
