"""
app/integrations/device_adapter.py — Adapter Pattern: a unified
interface that converts each manufacturer's RAW (different) format into
`CanonicalDeviceEvent`.

Adding a new manufacturer = ONLY means writing a NEW class implementing
this interface — business-logic layers such as
`TrafficProcessingService`/`ComputerVisionService` NEVER change (Open/
Closed Principle).
"""
from abc import ABC, abstractmethod
from typing import Any, Dict

from .canonical_models import CanonicalDeviceEvent, CanonicalDeviceStatus

# Vendor payloads are genuinely heterogeneous external JSON — `Dict[str,
# Any]` is the accurate type (JSON object keys are always `str`; values
# are whatever the vendor sends), not a lazy escape hatch.
RawPayload = Dict[str, Any]


class DeviceAdapter(ABC):
    """The base interface that ALL manufacturer adapters MUST
    IMPLEMENT."""

    vendor_name: str = "GENERIC"

    @abstractmethod
    def parse_event(self, raw_payload: RawPayload) -> CanonicalDeviceEvent:
        ...

    @abstractmethod
    def parse_status(self, raw_payload: RawPayload) -> CanonicalDeviceStatus:
        ...


class GenericJSONAdapter(DeviceAdapter):
    """For (next-generation/open-standard) devices that already send
    JSON in a format CLOSE to the CDM — maps almost directly."""
    vendor_name = "GENERIC"

    def parse_event(self, raw_payload: RawPayload) -> CanonicalDeviceEvent:
        return CanonicalDeviceEvent(
            device_code=raw_payload["device_code"], device_type=raw_payload.get("device_type", "RADAR"),
            plate_text=raw_payload.get("plate"), speed_kmh=raw_payload.get("speed"),
            event_type=raw_payload.get("event_type"), confidence=raw_payload.get("confidence"),
            timestamp_iso=raw_payload["timestamp"], raw_vendor_payload=raw_payload,
        )

    def parse_status(self, raw_payload: RawPayload) -> CanonicalDeviceStatus:
        return CanonicalDeviceStatus(
            device_code=raw_payload["device_code"], device_type=raw_payload.get("device_type", "RADAR"),
            healthy=raw_payload.get("healthy", True), temperature_c=raw_payload.get("temp"),
            raw_vendor_payload=raw_payload,
        )


class BoschRadarAdapter(DeviceAdapter):
    """EXAMPLE (illustrative) for Bosch-type radars — the raw field names
    are different (`unitId`/`kmh`/`ts_epoch`) and the epoch timestamp is
    converted to ISO."""
    vendor_name = "BOSCH"

    def parse_event(self, raw_payload: RawPayload) -> CanonicalDeviceEvent:
        from datetime import datetime, timezone
        ts = datetime.fromtimestamp(raw_payload["ts_epoch"], tz=timezone.utc).isoformat()
        return CanonicalDeviceEvent(
            device_code=raw_payload["unitId"], device_type="RADAR",
            plate_text=raw_payload.get("plateRead"), speed_kmh=raw_payload.get("kmh"),
            event_type=None, confidence=raw_payload.get("ocrScore"),
            timestamp_iso=ts, raw_vendor_payload=raw_payload,
        )

    def parse_status(self, raw_payload: RawPayload) -> CanonicalDeviceStatus:
        return CanonicalDeviceStatus(
            device_code=raw_payload["unitId"], device_type="RADAR",
            healthy=raw_payload.get("state") == "OK", temperature_c=raw_payload.get("tempC"),
            raw_vendor_payload=raw_payload,
        )


class HikvisionCameraAdapter(DeviceAdapter):
    """EXAMPLE for Hikvision-type cameras — event types arrive as
    ISAPI-like internal codes and are mapped to the CDM."""
    vendor_name = "HIKVISION"

    _EVENT_MAP: Dict[str, str] = {
        "SBD_ALARM": "SEATBELT", "MPH_ALARM": "PHONE_USE", "WWD_ALARM": "WRONG_WAY",
    }

    def parse_event(self, raw_payload: RawPayload) -> CanonicalDeviceEvent:
        # `raw_payload.get("eventType")` is genuinely `Optional[str]` (the
        # vendor may omit the field) — `_EVENT_MAP` is `str`-keyed, so the
        # lookup key must never be `None`. Defaulting to `""` (never a real
        # `_EVENT_MAP` key) preserves the exact same fallback behavior
        # ("SUSPICIOUS_BEHAVIOR") while keeping the key type accurate.
        event_type_raw = raw_payload.get("eventType", "")
        return CanonicalDeviceEvent(
            device_code=raw_payload["channelId"], device_type="CAMERA",
            plate_text=raw_payload.get("plateNo"), speed_kmh=None,
            event_type=self._EVENT_MAP.get(event_type_raw, "SUSPICIOUS_BEHAVIOR"),
            confidence=raw_payload.get("similarity", 0) * 100 if raw_payload.get("similarity") else None,
            timestamp_iso=raw_payload["dateTime"], raw_vendor_payload=raw_payload,
        )

    def parse_status(self, raw_payload: RawPayload) -> CanonicalDeviceStatus:
        return CanonicalDeviceStatus(
            device_code=raw_payload["channelId"], device_type="CAMERA",
            healthy=raw_payload.get("online", False), raw_vendor_payload=raw_payload,
        )


ADAPTER_REGISTRY: Dict[str, DeviceAdapter] = {
    "GENERIC": GenericJSONAdapter(),
    "BOSCH": BoschRadarAdapter(),
    "HIKVISION": HikvisionCameraAdapter(),
}


def get_adapter(vendor_name: str) -> DeviceAdapter:
    adapter = ADAPTER_REGISTRY.get(vendor_name.upper())
    if adapter is None:
        raise KeyError(f"Naməlum istehsalçı adapter-i: {vendor_name}")
    return adapter
