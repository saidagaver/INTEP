"""
Country-specific license plate validation profiles.

This package contains:

    - country-neutral validator interfaces;
    - country-specific validation profiles;
    - generic fallback validation;
    - validator registry and discovery.

The core application should depend on the abstractions and
registry exposed here rather than importing country-specific
modules directly.
"""

from .az import AzerbaijanPlateValidator
from .base import (
    PlateValidationResult,
    PlateValidator,
)
from .generic import GenericPlateValidator
from .registry import (
    get_plate_validator,
    get_supported_country_codes,
    get_validator_registry_snapshot,
    is_country_supported,
    normalize_country_code,
    register_plate_validator,
    unregister_plate_validator,
)


__all__ = [
    "AzerbaijanPlateValidator",
    "GenericPlateValidator",
    "PlateValidationResult",
    "PlateValidator",
    "get_plate_validator",
    "get_supported_country_codes",
    "get_validator_registry_snapshot",
    "is_country_supported",
    "normalize_country_code",
    "register_plate_validator",
    "unregister_plate_validator",
]