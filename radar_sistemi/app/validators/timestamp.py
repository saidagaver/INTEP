"""app/validators/timestamp.py — ISO8601 timestamp validation."""
from datetime import datetime, timedelta

from ..exceptions import ValidationException
from ..utils.datetime_utils import now_azt

_MAX_FUTURE_SKEW = timedelta(minutes=5)   # tolerance for the radar clock running slightly ahead


def validate_timestamp(value) -> datetime:
    """`value` can be a `datetime` OR an ISO8601 string. It must be
    timezone-aware — a naive (`tzinfo=None`) value is REJECTED, because
    in this system ALL timestamps are explicitly recorded in AZT
    (+04:00)."""
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValidationException("timestamp", "ISO8601 formatında deyil", value) from exc
    elif isinstance(value, datetime):
        dt = value
    else:
        raise ValidationException("timestamp", f"dəstəklənməyən tip: {type(value)}", value)

    if dt.tzinfo is None:
        raise ValidationException("timestamp", "timezone-aware olmalıdır (naiv datetime qəbul edilmir)", str(value))

    if dt > now_azt() + _MAX_FUTURE_SKEW:
        raise ValidationException("timestamp", "gələcəkdə (indiki vaxtdan çox irəlidə)dir", str(value))

    return dt
