"""
app/validators/plate.py — Country-aware license plate validation facade.

The public API remains backward compatible while the active country
profile is selected through application configuration.

Configuration:

    RADAR_COUNTRY_CODE=AZ

The validator resolution flow is:

    normalize_plate()
            │
            ▼
    get_settings().country_code
            │
            ▼
    Country Validator Registry
            │
        ┌───┴────┐
        ▼        ▼
       AZ       Generic

Existing callers can continue to use:

    normalize_plate(raw)
    is_motorcycle_plate(normalized_plate)
    InvalidPlateError

Country-aware callers may explicitly provide:

    normalize_plate(
        raw,
        country_code="AZ",
    )
"""

from __future__ import annotations

from typing import Optional

from ..config.settings import get_settings
from ..exceptions import ValidationException
from .country_profiles import (
    PlateValidationResult,
    get_plate_validator,
)


class InvalidPlateError(ValidationException):
    """
    Raised when a license plate cannot be validated or normalized.
    """

    def __init__(
        self,
        message: str,
        value: str = "",
    ):
        super().__init__(
            field="plate",
            message=message,
            value=value,
        )


def _resolve_country_code(
    country_code: Optional[str],
) -> str:
    """
    Resolve the country code.

    If an explicit country code is provided, it takes precedence.

    Otherwise the deployment configuration is used:

        Settings.country_code
    """
    if country_code is not None:
        return country_code.strip().upper()

    return (
        get_settings()
        .country_code
        .strip()
        .upper()
    )


def normalize_plate(
    raw: str,
    country_code: Optional[str] = None,
) -> str:
    """
    Normalize a license plate using the active country profile.

    Examples:

        normalize_plate(
            "77-XY-777"
        )

    Uses:

        RADAR_COUNTRY_CODE
            ↓
        AzerbaijanPlateValidator

    Explicit override:

        normalize_plate(
            "77-XY-777",
            country_code="AZ",
        )
    """
    resolved_country_code = _resolve_country_code(
        country_code
    )

    validator = get_plate_validator(
        resolved_country_code
    )

    try:
        result = validator.validate(raw)

    except ValueError as exc:
        raise InvalidPlateError(
            message=str(exc),
            value=(
                ""
                if raw is None
                else str(raw)
            ),
        ) from exc

    if not result.is_valid:

        raise InvalidPlateError(
            message=(
                result.error_message
                or "Invalid license plate"
            ),
            value=(
                ""
                if raw is None
                else str(raw)
            ),
        )

    if not result.normalized_value:

        raise InvalidPlateError(
            message=(
                "License plate normalization failed"
            ),
            value=(
                ""
                if raw is None
                else str(raw)
            ),
        )

    return result.normalized_value


def validate_plate(
    raw: str,
    country_code: Optional[str] = None,
) -> PlateValidationResult:
    """
    Validate a license plate and return a structured result.

    Validation failures are represented in the result object rather
    than raised as InvalidPlateError.
    """
    resolved_country_code = _resolve_country_code(
        country_code
    )

    validator = get_plate_validator(
        resolved_country_code
    )

    return validator.validate(raw)


def is_valid_plate(
    raw: str,
    country_code: Optional[str] = None,
) -> bool:
    """
    Return True when the plate is valid.
    """
    return validate_plate(
        raw,
        country_code,
    ).is_valid


def is_motorcycle_plate(
    normalized_plate: str,
) -> bool:
    """
    Determine whether a normalized plate has a two-digit suffix.

    Examples:

        "77 XY 12"
            → True

        "77 XY 777"
            → False
    """
    if not normalized_plate:
        return False

    parts = normalized_plate.strip().split()

    if not parts:
        return False

    tail = parts[-1]

    return len(tail) == 2


def normalize_az_plate(
    raw: str,
) -> str:
    """
    Explicit Azerbaijan-specific normalization helper.
    """
    return normalize_plate(
        raw,
        country_code="AZ",
    )


def get_plate_validation_result(
    raw: str,
    country_code: Optional[str] = None,
) -> PlateValidationResult:
    """
    Return the complete structured validation result.
    """
    return validate_plate(
        raw,
        country_code,
    )


__all__ = [
    "InvalidPlateError",
    "normalize_plate",
    "normalize_az_plate",
    "validate_plate",
    "is_valid_plate",
    "is_motorcycle_plate",
    "get_plate_validation_result",
]