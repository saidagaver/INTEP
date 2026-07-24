"""
Generic country-neutral license plate validation profile.

This validator is intentionally permissive.

It is used when:

    1. The country is not known yet.
    2. A country-specific profile is not installed.
    3. An ANPR/OCR model has produced text but country detection
       has not yet completed.
    4. A multi-country deployment needs a temporary fallback.

The GenericPlateValidator must NOT replace country-specific legal
validation. It only validates that the OCR result is structurally
usable.
"""

from __future__ import annotations

import re

from .base import PlateValidationResult, PlateValidator


# Generic plate characters.
#
# We intentionally support:
#
#   A-Z
#   0-9
#
# Separators such as spaces and hyphens are removed during
# normalization.
_ALLOWED_CHARACTERS_RE = re.compile(
    r"^[A-Z0-9]+$"
)


class GenericPlateValidator(PlateValidator):
    """
    Country-neutral fallback plate validator.

    This validator does not claim that a plate is legally valid
    in any specific country.

    It only verifies that the recognized value is structurally
    usable as an ANPR/OCR result.
    """

    @property
    def country_code(self) -> str:
        """
        Generic / unknown country identifier.

        "XX" is used as an internal unknown-country code.
        """
        return "XX"

    def normalize(self, raw: str) -> str:
        """
        Normalize a generic license plate.

        Examples:

            "77-XY-777"
                → "77 XY 777"

            "ABC 123"
                → "ABC 123"

            "B1234ABC"
                → "B1234ABC"

        The generic validator does not attempt to determine
        country-specific grouping rules.
        """
        if raw is None or not str(raw).strip():
            raise ValueError(
                "License plate cannot be empty"
            )

        compact = re.sub(
            r"[\s\-]+",
            "",
            str(raw).strip().upper(),
        )

        if not compact:
            raise ValueError(
                "License plate cannot be empty"
            )

        if not _ALLOWED_CHARACTERS_RE.fullmatch(compact):
            raise ValueError(
                "License plate contains unsupported characters"
            )

        # Generic normalization intentionally preserves the
        # recognized sequence without inventing country-specific
        # grouping rules.
        return compact

    def validate(self, raw: str) -> PlateValidationResult:
        """
        Validate a generic ANPR/OCR plate result.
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

        except ValueError as exc:
            return PlateValidationResult(
                is_valid=False,
                raw_value=raw_value,
                country_code=self.country_code,
                error_code="INVALID_GENERIC_PLATE",
                error_message=str(exc),
            )

        return PlateValidationResult(
            is_valid=True,
            raw_value=raw_value,
            normalized_value=normalized,
            country_code=self.country_code,
            plate_type="UNKNOWN",
        )