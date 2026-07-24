"""app/validators/gps.py — range validation for GPS coordinates."""
from typing import Optional

from ..exceptions import ValidationException


def validate_gps(lat: Optional[float], lon: Optional[float]) -> None:
    """`lat`/`lon` can BOTH be `None` (a radar may record without GPS),
    BUT if one is provided the OTHER must be provided too, and both must
    be within a valid range."""
    if lat is None and lon is None:
        return
    if lat is None or lon is None:
        raise ValidationException("gps", "lat və lon BİRGƏ verilməlidir (yalnız biri yox)", (lat, lon))
    if not (-90.0 <= lat <= 90.0):
        raise ValidationException("lat", "diapazon [-90, 90] xaricindədir", lat)
    if not (-180.0 <= lon <= 180.0):
        raise ValidationException("lon", "diapazon [-180, 180] xaricindədir", lon)
