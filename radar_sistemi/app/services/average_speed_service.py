"""
app/services/average_speed_service.py — v5: average-speed calculation
(extracted into its own service from item (b) of v4's `speed_engine.py`).

Mathematical basis (inherited from v3, UNCHANGED): Tmin = Σ(Si/Vi) — the
MINIMUM time required to traverse each segment of the route without
exceeding the limit. If the actual crossing time is less than Tmin, this
is mathematical proof that the driver exceeded the limit (see
`RouteService.find_route` — the most favorable route for the driver is
selected).
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from ..utils.datetime_utils import parse_iso
from .route_service import RouteService


@dataclass
class AverageSpeedCandidate:
    measured_speed: float
    limit_used: float
    radar_from: str
    radar_to: str
    distance_km: float
    duration_sec: float
    route_path: str


class AverageSpeedService:
    def __init__(self, vehicle_pass_repository, route_service: RouteService, stale_cache_minutes: int):
        self.vehicle_pass_repository = vehicle_pass_repository
        self.route_service = route_service
        self.stale_cache_minutes = stale_cache_minutes

    def evaluate(self, conn, plate: str, prev_radar: str, prev_ts_iso: str, radar_code: str,
                 ts: datetime, ts_iso: str) -> Optional[AverageSpeedCandidate]:
        # Phase 1 audit finding: PREVIOUSLY `datetime.fromisoformat()` was
        # called directly — BYPASSING the project's OWN timezone-safe
        # `parse_iso()` helper. In practice `prev_ts_iso` is ALWAYS written
        # from an aware `ts.isoformat()`, BUT `parse_iso()` provides an
        # extra layer of protection by silently converting a naive value
        # to the configured timezone (instead of raising).
        prev_ts = parse_iso(prev_ts_iso)
        elapsed_sec = (ts - prev_ts).total_seconds()
        stale = elapsed_sec > self.stale_cache_minutes * 60 or elapsed_sec <= 0

        if stale or prev_radar == radar_code:
            return None

        route = self.route_service.find_route(prev_radar, radar_code, raise_if_missing=False)
        if route is None or route.distance_km <= 0 or route.tmin_hours <= 0:
            return None

        elapsed_hours = elapsed_sec / 3600.0
        avg_speed = route.distance_km / elapsed_hours
        effective_limit = route.distance_km / route.tmin_hours
        exceeded = elapsed_hours < route.tmin_hours
        route_path_str = ",".join(route.path)

        self.vehicle_pass_repository.log_average_speed(
            conn, plate, prev_radar, radar_code, route_path_str, route.distance_km,
            elapsed_sec, avg_speed, effective_limit, exceeded, ts_iso,
        )

        if not exceeded:
            return None

        return AverageSpeedCandidate(
            measured_speed=avg_speed, limit_used=effective_limit, radar_from=prev_radar,
            radar_to=radar_code, distance_km=route.distance_km, duration_sec=elapsed_sec,
            route_path=route_path_str,
        )
