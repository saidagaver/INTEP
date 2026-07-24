"""tests/integration/national_platform/test_integrations.py — Adapter Pattern
(Canonical Data Model) + Integration Hub retry/DLQ."""
import pytest

from radar_sistemi.app.integrations.device_adapter import BoschRadarAdapter, HikvisionCameraAdapter, get_adapter
from radar_sistemi.app.integrations.integration_hub import IntegrationHub


def test_bosch_adapter_maps_to_canonical_model():
    event = BoschRadarAdapter().parse_event({
        "unitId": "RADAR-99", "plateRead": "77AB123", "kmh": 105,
        "ts_epoch": 1752600000, "ocrScore": 0.91,
    })
    assert event.device_code == "RADAR-99"
    assert event.device_type == "RADAR"
    assert event.speed_kmh == 105
    assert event.raw_vendor_payload["unitId"] == "RADAR-99"  # orijinal payload AUDIT üçün saxlanılır


def test_hikvision_adapter_maps_event_type_and_confidence():
    event = HikvisionCameraAdapter().parse_event({
        "channelId": "CAM-77", "plateNo": "10CD456", "eventType": "SBD_ALARM",
        "similarity": 0.87, "dateTime": "2026-07-15T10:00:00+04:00",
    })
    assert event.event_type == "SEATBELT"
    assert event.confidence == 87.0
    assert event.device_type == "CAMERA"


def test_get_adapter_by_name():
    assert isinstance(get_adapter("bosch"), BoschRadarAdapter)  # case-insensitive
    with pytest.raises(KeyError):
        get_adapter("UNKNOWN_VENDOR")


def test_integration_hub_retries_then_succeeds():
    hub = IntegrationHub(max_attempts=3)
    calls = {"n": 0}

    def handler(payload):
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("temporary failure")

    assert hub.dispatch({"x": 1}, handler) is True
    assert calls["n"] == 2
    assert len(hub.list_dead_letters()) == 0


def test_integration_hub_dead_letters_after_max_attempts():
    hub = IntegrationHub(max_attempts=2)

    def always_fails(payload):
        raise RuntimeError("permanent failure")

    assert hub.dispatch({"x": 1}, always_fails) is False
    assert len(hub.list_dead_letters()) == 1


def test_requeue_dead_letter_can_succeed():
    hub = IntegrationHub(max_attempts=1)
    state = {"should_fail": True}

    def handler(payload):
        if state["should_fail"]:
            raise RuntimeError("still failing")

    hub.dispatch({"x": 1}, handler)
    assert len(hub.list_dead_letters()) == 1

    state["should_fail"] = False
    assert hub.requeue_dead_letter(0, handler) is True
    assert len(hub.list_dead_letters()) == 0
