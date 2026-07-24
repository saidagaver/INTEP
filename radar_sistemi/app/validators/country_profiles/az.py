"""
Azerbaijan license plate validation profile.

This module contains Azerbaijan-specific license plate rules.
The global platform must not depend directly on these rules.

IMPORTANT:
The current regular expression is an implementation approximation
and must be verified against the official Azerbaijan registration
plate standard before production deployment.
"""

from __future__ import annotations

import re

from .base import PlateValidationResult, PlateValidator


# Current implementation approximation of the Azerbaijan plate format:
#
#   2 digits + 1-2 Latin letters + 2-3 digits
#
# Examples:
#
#   77 XY 777
#   10 AA 123
#   99 A 12
#
# IMPORTANT:
# This is not a legal certification of the official national format.
# The official standard must be verified before production deployment.
_COMPACT_RE = re.compile(
    r"^(\d{2})([A-Z]{1,2})(\d{2,3})$"
)


class AzerbaijanPlateValidator(PlateValidator):
    """
    Validator and normalizer for Azerbaijan registration plates.

    Country code:
        AZ

    Supported canonical format:

        NN LL NNN

    or:

        NN LL NN

    depending on the number of trailing digits.
    """

    @property
    def country_code(self) -> str:
        return "AZ"

    def normalize(self, raw: str) -> str:
        """
        Normalize an Azerbaijan plate into canonical format.

        Accepted input examples:

            77 XY 777
            77-XY-777
            77XY777
            10 AA 12

        Canonical output:

            77 XY 777
            10 AA 12
        """
        if raw is None or not str(raw).strip():
            raise ValueError("License plate cannot be empty")

        compact = re.sub(
            r"[\s\-]+",
            "",
            str(raw).strip().upper(),
        )

        match = _COMPACT_RE.fullmatch(compact)

        if not match:
            raise ValueError(
                "Invalid Azerbaijan license plate format"
            )

        region, letters, digits = match.groups()

        return f"{region} {letters} {digits}"

    def validate(self, raw: str) -> PlateValidationResult:
        """
        Validate and normalize an Azerbaijan license plate.

        Ordinary validation failures are returned as a structured
        PlateValidationResult rather than being raised as exceptions.
        """
        raw_value = "" if raw is None else str(raw)

        if not raw_value.strip():
            return PlateValidationResult(
                is_valid=False,
                raw_value=raw_value,
                country_code=self.country_code,
                error_code="PLATE_EMPTY",
                error_message="License plate cannot be empty",
            )

        try:
            normalized = self.normalize(raw_value)

        except ValueError:
            return PlateValidationResult(
                is_valid=False,
                raw_value=raw_value,
                country_code=self.country_code,
                error_code="INVALID_AZ_PLATE_FORMAT",
                error_message=(
                    "Invalid Azerbaijan license plate format"
                ),
            )

        return PlateValidationResult(
            is_valid=True,
            raw_value=raw_value,
            normalized_value=normalized,
            country_code=self.country_code,
            plate_type=self.detect_plate_type(normalized),
        )

    def detect_plate_type(
        self,
        normalized_plate: str,
    ) -> str:
        """
        Detect the basic Azerbaijan plate type.

        Current classification:

            2 trailing digits:
                motorcycle / special short format candidate

            3 trailing digits:
                standard vehicle format candidate

        This classification must be confirmed against the official
        Azerbaijan registration classification before production use.
        """
        tail = normalized_plate.split()[-1]

        if len(tail) == 2:
            return "MOTORCYCLE_OR_SHORT_FORMAT"

        if len(tail) == 3:
            return "STANDARD_VEHICLE"

        return "UNKNOWN"


def normalize_azerbaijan_plate(raw: str) -> str:
    """
    Backward-compatible convenience function.

    This allows existing code to use the new Country Profile without
    immediately requiring a complete system-wide refactor.
    """
    return AzerbaijanPlateValidator().normalize(raw)


def is_azerbaijan_plate_valid(raw: str) -> bool:
    """
    Return whether the supplied value is a valid Azerbaijan plate.
    """
    return AzerbaijanPlateValidator().is_valid(raw)