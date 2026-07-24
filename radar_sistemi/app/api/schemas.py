"""
app/api/schemas.py — Pydantic models for input/output at the HTTP
boundary.

NOTE: these do NOT REPLACE the dataclasses in `app/schemas/dto.py`
(`PassEventDTO`, etc.) — those DTOs are the INTERNAL, already
self-validating boundary of the service layer. These models INSTEAD
validate the HTTP-SPECIFIC (untrusted, raw JSON) input boundary, and are
then CONVERTED into the internal DTOs (see `routers/`). Keeping the two
boundaries SEPARATE is intentional — even if the HTTP format (JSON)
changes, the internal domain models remain UNTOUCHED (Clean
Architecture: external details do NOT LEAK into internal layers)."""
from typing import List, Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str
    mfa_code: Optional[str] = None
    device: Optional[str] = None
    device_fingerprint: Optional[str] = None


class LoginResponse(BaseModel):
    username: str
    session_id: str
    access_token: str
    refresh_token: str


class RefreshRequest(BaseModel):
    refresh_token: str


class RadarPassRequest(BaseModel):
    """The HTTP-boundary form of `PassEventDTO` — see the module docstring."""
    plate: str
    radar_code: str
    instant_speed: float = Field(gt=0)
    timestamp: Optional[str] = None  # ISO8601; if not provided, server time is used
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
    image_sha256: Optional[str] = None


class ViolationResponse(BaseModel):
    id: int
    plate: str
    violation_type: str
    radar_from: Optional[str]
    radar_to: Optional[str]
    measured_speed: Optional[float]
    limit_used: Optional[float]
    law_code: Optional[str]
    fine_amount: Optional[float]
    penalty_points: Optional[int]
    is_exempt: bool
    occurred_at: str
    status: str


class ViolationListResponse(BaseModel):
    items: List[ViolationResponse]
    limit: int
    offset: int
    total: int


class HealthResponse(BaseModel):
    status: str
    version: str


class ReadinessResponse(BaseModel):
    status: str
    checks: dict
