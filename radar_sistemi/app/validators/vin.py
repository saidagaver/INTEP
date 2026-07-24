"""
app/validators/vin.py — v5 (Phase 2 §15): VIN (Vehicle Identification
Number) validation.

FORMAT: ISO 3779 — 17 characters, the letters `I`/`O`/`Q` are NOT USED
(so they are not confused with the digits 1/0). This rule is GLOBAL.

CHECK DIGIT (position 9): REQUIRED ONLY under the North American (NHTSA)
standard — it does not work with the same algorithm everywhere in the
world. That's why `validate_vin(..., require_checksum=False)` is the
DEFAULT; if `True` is passed, an additional check is performed (see
`_check_digit()`).
"""
import re

from ..exceptions import ValidationException

_VIN_RE = re.compile(r'^[A-HJ-NPR-Z0-9]{17}$')  # excluding I, O, Q

_TRANSLITERATION = {
    **{c: v for c, v in zip("ABCDEFGH", [1, 2, 3, 4, 5, 6, 7, 8])},
    **{c: v for c, v in zip("JKLMN", [1, 2, 3, 4, 5])},
    "P": 7, "R": 9,
    **{c: v for c, v in zip("STUVWXYZ", [2, 3, 4, 5, 6, 7, 8, 9])},
    **{str(d): d for d in range(10)},
}
_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]


class InvalidVINError(ValidationException):
    def __init__(self, message: str, value: str = ""):
        super().__init__(field="vin", message=message, value=value)


def _check_digit(vin: str) -> str:
    total = sum(_TRANSLITERATION[c] * w for c, w in zip(vin, _WEIGHTS))
    remainder = total % 11
    return "X" if remainder == 10 else str(remainder)


def validate_vin(raw: str, require_checksum: bool = False) -> str:
    """Converts the VIN to uppercase and validates it, returning the
    canonicalized form. Raises `InvalidVINError` if invalid."""
    if raw is None or not str(raw).strip():
        raise InvalidVINError("VIN boşdur", value=str(raw))

    vin = str(raw).strip().upper()
    if not _VIN_RE.match(vin):
        raise InvalidVINError(
            "VIN 17 simvoldan ibarət olmalı və I/O/Q hərflərini İSTİFADƏ ETMƏMƏLİDİR", value=vin
        )

    if require_checksum:
        expected = _check_digit(vin)
        if vin[8] != expected:
            raise InvalidVINError(
                f"VIN check-digit uyğun gəlmir (9-cu mövqe: gözlənilən '{expected}', "
                f"tapılan '{vin[8]}') — YALNIZ Şimali Amerika VIN-ləri üçün etibarlıdır",
                value=vin,
            )
    return vin
