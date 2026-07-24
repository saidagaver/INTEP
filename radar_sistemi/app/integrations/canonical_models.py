"""app/integrations/canonical_models.py — Canonical Data Model (CDM).

All external (manufacturer-specific) formats are FIRST converted to
these structures — the rest of the system works ONLY with these.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CanonicalDeviceEvent:
    """UNIFIED event form for a radar/camera — independent of manufacturer."""
    device_code: str
    device_type: str          # 'RADAR' | 'CAMERA'
    plate_text: Optional[str]
    speed_kmh: Optional[float]
    event_type: Optional[str]  # for CV events (SEATBELT, PHONE_USE, ...)
    confidence: Optional[float]
    timestamp_iso: str
    raw_vendor_payload: dict = field(default_factory=dict)  # original payload kept for audit/debug purposes


@dataclass
class CanonicalDeviceStatus:
    device_code: str
    device_type: str
    healthy: bool
    temperature_c: Optional[float] = None
    network_ok: bool = True
    raw_vendor_payload: dict = field(default_factory=dict)
