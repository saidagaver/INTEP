"""
License plate validator registry.

This module provides a central registry for country-specific
license plate validators.

The rest of the application should obtain validators through
this module instead of directly importing country-specific
implementations.

Example:

    validator = get_plate_validator("AZ")

    result = validator.validate("77-XY-777")

This architecture allows new countries to be added without
modifying the core business logic.
"""

from __future__ import annotations

from typing import Dict, Optional, Type

from .az import AzerbaijanPlateValidator
from .base import PlateValidator
from .generic import GenericPlateValidator


# Registered country-specific validator implementations.
#
# New countries can be added here initially:
#
#     "TR": TurkeyPlateValidator,
#     "DE": GermanyPlateValidator,
#
# Later this registry can be replaced with a plugin discovery
# mechanism without changing the rest of the application.
_VALIDATOR_REGISTRY: Dict[str, Type[PlateValidator]] = {
    "AZ": AzerbaijanPlateValidator,
}


_GENERIC_VALIDATOR = GenericPlateValidator()


def normalize_country_code(
    country_code: Optional[str],
) -> Optional[str]:
    """
    Normalize a country code.

    Examples:

        "az"       → "AZ"
        " AZ "     → "AZ"
        None       → None
        ""         → None
    """
    if country_code is None:
        return None

    normalized = str(country_code).strip().upper()

    if not normalized:
        return None

    return normalized


def register_plate_validator(
    country_code: str,
    validator_class: Type[PlateValidator],
) -> None:
    """
    Register a country-specific validator.

    This is intentionally explicit.

    A validator must:

        1. Inherit from PlateValidator.
        2. Expose a valid country_code property.
        3. Implement normalize().
        4. Implement validate().

    Example:

        register_plate_validator(
            "TR",
            TurkeyPlateValidator,
        )
    """
    normalized_code = normalize_country_code(country_code)

    if normalized_code is None:
        raise ValueError(
            "Country code cannot be empty"
        )

    if len(normalized_code) != 2:
        raise ValueError(
            "Country code must be ISO 3166-1 alpha-2 format"
        )

    if not issubclass(
        validator_class,
        PlateValidator,
    ):
        raise TypeError(
            "Validator must inherit from PlateValidator"
        )

    _VALIDATOR_REGISTRY[normalized_code] = validator_class


def unregister_plate_validator(
    country_code: str,
) -> None:
    """
    Remove a country-specific validator.

    The generic validator is never removed.
    """
    normalized_code = normalize_country_code(country_code)

    if normalized_code is None:
        return

    _VALIDATOR_REGISTRY.pop(
        normalized_code,
        None,
    )


def is_country_supported(
    country_code: Optional[str],
) -> bool:
    """
    Return whether a country-specific validator exists.
    """
    normalized_code = normalize_country_code(
        country_code
    )

    if normalized_code is None:
        return False

    return normalized_code in _VALIDATOR_REGISTRY


def get_plate_validator(
    country_code: Optional[str] = None,
) -> PlateValidator:
    """
    Return the appropriate plate validator.

    Behavior:

        "AZ"
            → AzerbaijanPlateValidator

        "az"
            → AzerbaijanPlateValidator

        None
            → GenericPlateValidator

        "XX"
            → GenericPlateValidator

        Unknown country
            → GenericPlateValidator
    """
    normalized_code = normalize_country_code(
        country_code
    )

    if normalized_code is None:
        return _GENERIC_VALIDATOR

    validator_class = _VALIDATOR_REGISTRY.get(
        normalized_code
    )

    if validator_class is None:
        return _GENERIC_VALIDATOR

    return validator_class()


def get_supported_country_codes() -> tuple[str, ...]:
    """
    Return all registered country codes.

    The result is sorted to ensure deterministic behavior.
    """
    return tuple(
        sorted(
            _VALIDATOR_REGISTRY.keys()
        )
    )


def get_validator_registry_snapshot() -> Dict[str, str]:
    """
    Return a read-only-style snapshot of the registry.

    This is useful for:

        - diagnostics;
        - health checks;
        - API metadata;
        - administrative interfaces;
        - automated tests.

    The returned dictionary is a copy and modifying it does not
    modify the actual registry.
    """
    return {
        country_code: validator_class.__name__
        for country_code, validator_class
        in _VALIDATOR_REGISTRY.items()
    }