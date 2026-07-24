"""tests/unit/test_validators.py — plate/vin/gps/speed/timestamp validasiyaları."""
from datetime import datetime, timedelta

import pytest

from radar_sistemi.app.exceptions import ValidationException
from radar_sistemi.app.utils.datetime_utils import now_azt
from radar_sistemi.app.validators.gps import validate_gps
from radar_sistemi.app.validators.plate import InvalidPlateError, is_motorcycle_plate, normalize_plate
from radar_sistemi.app.validators.speed import validate_speed
from radar_sistemi.app.validators.timestamp import validate_timestamp
from radar_sistemi.app.validators.vin import InvalidVINError, validate_vin


@pytest.mark.parametrize("raw,expected", [
    ("77xy777", "77 XY 777"),
    ("77 XY 777", "77 XY 777"),
    ("77-XY-777", "77 XY 777"),
    ("10 ab 12", "10 AB 12"),
])
def test_normalize_plate_variants_equivalent(raw, expected):
    assert normalize_plate(raw) == expected


def test_normalize_plate_rejects_garbage():
    with pytest.raises(InvalidPlateError):
        normalize_plate("ABCDEFG")


def test_is_motorcycle_plate():
    assert is_motorcycle_plate("10 AB 12") is True
    assert is_motorcycle_plate("77 XY 777") is False


def test_validate_vin_accepts_valid_format():
    assert validate_vin("VF1AAAAA000123456") == "VF1AAAAA000123456"


def test_validate_vin_rejects_bad_length():
    with pytest.raises(InvalidVINError):
        validate_vin("TOO-SHORT")


def test_validate_vin_rejects_forbidden_letters():
    with pytest.raises(InvalidVINError):
        validate_vin("IOQAAAAA000123456")  # I/O/Q qadağandır


def test_validate_gps_accepts_valid_pair():
    validate_gps(40.4, 49.86)  # xəta qaldırmamalıdır


def test_validate_gps_rejects_out_of_range():
    with pytest.raises(ValidationException):
        validate_gps(200.0, 49.86)


def test_validate_gps_rejects_partial_pair():
    with pytest.raises(ValidationException):
        validate_gps(40.4, None)


def test_validate_speed_rejects_negative():
    with pytest.raises(ValidationException):
        validate_speed(-5)


def test_validate_speed_rejects_implausible():
    with pytest.raises(ValidationException):
        validate_speed(500)


def test_validate_timestamp_rejects_naive():
    with pytest.raises(ValidationException):
        validate_timestamp(datetime(2026, 1, 1))


def test_validate_timestamp_accepts_aware():
    validate_timestamp(now_azt())


def test_validate_timestamp_rejects_far_future():
    with pytest.raises(ValidationException):
        validate_timestamp(now_azt() + timedelta(days=1))
