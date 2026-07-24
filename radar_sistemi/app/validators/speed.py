"""app/validators/speed.py — checks that the speed value is within a
plausible range (to catch sensor errors/bogus values early)."""
from ..exceptions import ValidationException

MAX_PLAUSIBLE_SPEED_KMH = 400.0  # a value above this is almost certainly a sensor error


def validate_speed(speed_kmh: float) -> None:
    if speed_kmh < 0:
        raise ValidationException("instant_speed", "mənfi ola bilməz", speed_kmh)
    if speed_kmh > MAX_PLAUSIBLE_SPEED_KMH:
        raise ValidationException(
            "instant_speed", f"ağlabatan həddi ({MAX_PLAUSIBLE_SPEED_KMH} km/saat) keçir "
            f"— sensor xətası ehtimalı yüksəkdir", speed_kmh,
        )
