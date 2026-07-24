"""
Country-neutral license plate validation interfaces.

This module defines the abstraction layer for country-specific
license plate validation and normalization.

Country-specific implementations must inherit from PlateValidator.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class PlateValidationResult:
    """
    Normalized result of a license plate validation operation.

    Attributes:
        is_valid:
            Whether the plate is valid according to the selected
            country profile.

        raw_value:
            The original input value.

        normalized_value:
            Canonical representation of the plate.

        country_code:
            ISO 3166-1 alpha-2 country code where available.

        plate_type:
            Country-specific or generic plate type.

        confidence:
            Optional confidence score. This is useful when the result
            originates from an OCR/ANPR system.

        error_code:
            Machine-readable error code when validation fails.

        error_message:
            Human-readable error message when validation fails.
    """

    is_valid: bool
    raw_value: str
    normalized_value: Optional[str] = None
    country_code: Optional[str] = None
    plate_type: Optional[str] = None
    confidence: Optional[float] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class PlateValidator(ABC):
    """
    Country-neutral interface for license plate validation.

    The core platform must depend on this abstraction rather than
    directly depending on a specific country's plate format.

    Example implementations:

        AzerbaijanPlateValidator
        TurkeyPlateValidator
        GermanyPlateValidator
        GenericPlateValidator
    """

    @property
    @abstractmethod
    def country_code(self) -> str:
        """
        Return the ISO 3166-1 alpha-2 country code.

        Example:
            "AZ"
            "TR"
            "DE"
        """
        raise NotImplementedError

    @abstractmethod
    def normalize(self, raw: str) -> str:
        """
        Convert a raw plate value into its canonical representation.

        Example:

            Input:
                "77-XY-777"

            Output:
                "77 XY 777"
        """
        raise NotImplementedError

    @abstractmethod
    def validate(self, raw: str) -> PlateValidationResult:
        """
        Validate a raw license plate value.

        This method must not raise an exception for ordinary
        validation failures.

        Instead, it should return PlateValidationResult with:

            is_valid=False

        For programming or infrastructure errors, exceptions may
        still be raised.
        """
        raise NotImplementedError

    def is_valid(self, raw: str) -> bool:
        """
        Convenience method returning only the validation result.
        """
        return self.validate(raw).is_valid

    def normalize_or_none(self, raw: str) -> Optional[str]:
        """
        Normalize a plate value.

        Returns None when the value is invalid.
        """
        result = self.validate(raw)

        if not result.is_valid:
            return None

        return result.normalized_value

    def detect_plate_type(self, normalized_plate: str) -> Optional[str]:
        """
        Return a plate type where the country implementation
        supports such classification.

        Country-specific validators may override this method.
        """
        return None