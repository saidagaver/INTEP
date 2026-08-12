"""app/validators/radar_code.py — radar code format validation."""
import re

from ..exceptions import ValidationException

_RADAR_CODE_RE = re.compile(r'^[A-Z][A-Z0-9]*-\d{2,4}$')  # e.g. RADAR-01, RDR-1234


def validate_radar_code(raw: str) -> str:
    if raw is None or not str(raw).strip():
        raise ValidationException("radar_code", "is empty", raw)
    code = str(raw).strip().upper()
    if not _RADAR_CODE_RE.match(code):
        raise ValidationException(
            "radar_code",
            "format must be 'PREFIX-NN' (e.g. 'RADAR-01')",
            code,
        )
    return code
