"""
app/utils/datetime_utils.py — timezone-aware datetime utilities.

The active timezone is resolved from application configuration:

    RADAR_TIMEZONE=Asia/Baku

Examples:

    RADAR_TIMEZONE=Asia/Baku
    RADAR_TIMEZONE=Europe/Istanbul
    RADAR_TIMEZONE=Europe/Berlin
    RADAR_TIMEZONE=America/New_York

The application must not hardcode a country-specific timezone.

All internally generated timestamps are timezone-aware.

Backward compatibility:

    AZT
    now_azt()

are preserved for existing callers.

The name ``now_azt`` is retained for compatibility, but its actual
timezone is now controlled by RADAR_TIMEZONE.
"""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..config.settings import get_settings


@lru_cache(maxsize=32)
def get_configured_timezone(
    timezone_name: str,
) -> ZoneInfo:
    """
    Return a cached IANA timezone object.

    Example:

        get_configured_timezone(
            "Asia/Baku"
        )
    """
    try:
        return ZoneInfo(timezone_name)

    except ZoneInfoNotFoundError as exc:
        raise ValueError(
            f"Unknown IANA timezone: {timezone_name}"
        ) from exc


def get_application_timezone() -> ZoneInfo:
    """
    Return the timezone configured for the current deployment.
    """
    return get_configured_timezone(
        get_settings().timezone
    )


def now_local() -> datetime:
    """
    Return the current timezone-aware datetime in the
    configured application timezone.
    """
    return datetime.now(
        get_application_timezone()
    )


def now_utc() -> datetime:
    """
    Return the current timezone-aware UTC datetime.
    """
    return datetime.now(
        timezone.utc
    )


def now_azt() -> datetime:
    """
    Backward-compatible alias for the previous now_azt() API.

    Despite the historical name, the actual timezone is now resolved
    from RADAR_TIMEZONE.

    This preserves existing callers while removing the hardcoded
    Azerbaijan timezone dependency from the implementation.
    """
    return now_local()


def parse_iso(
    value: str,
) -> datetime:
    """
    Parse an ISO-8601 datetime string.

    Naive timestamps are interpreted in the configured application
    timezone.

    Timezone-aware timestamps preserve their supplied timezone.
    """
    parsed = datetime.fromisoformat(
        value
    )

    if parsed.tzinfo is None:
        return parsed.replace(
            tzinfo=get_application_timezone()
        )

    return parsed


def to_utc(
    value: datetime,
) -> datetime:
    """
    Convert a timezone-aware datetime to UTC.

    Naive datetimes are interpreted in the configured application
    timezone.
    """
    if value.tzinfo is None:
        value = value.replace(
            tzinfo=get_application_timezone()
        )

    return value.astimezone(
        timezone.utc
    )


def to_local(
    value: datetime,
) -> datetime:
    """
    Convert a datetime to the configured application timezone.

    Naive datetimes are interpreted in the configured application
    timezone.
    """
    if value.tzinfo is None:
        value = value.replace(
            tzinfo=get_application_timezone()
        )

    return value.astimezone(
        get_application_timezone()
    )


# ----------------------------------------------------------------------
# Backward-compatible historical constant
# ----------------------------------------------------------------------
#
# IMPORTANT:
#
# The old implementation exposed:
#
#     AZT = timezone(timedelta(hours=4))
#
# Existing code may still import AZT.
#
# We preserve the public symbol, but resolve it from the configured
# deployment timezone rather than hardcoding +04:00.
#
# The value is evaluated when this module is imported.
#
# For runtime timezone changes in the same process, clear the settings
# cache and restart/reload the application as recommended.
#
AZT = get_application_timezone()


__all__ = [
    "AZT",
    "get_application_timezone",
    "get_configured_timezone",
    "now_local",
    "now_utc",
    "now_azt",
    "parse_iso",
    "to_utc",
    "to_local",
]