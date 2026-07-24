"""app/repositories/route_repository.py — RouteCache / RouteHistory /
TrafficCondition / AlternativeRoute (§9)."""
from typing import List, Optional, Tuple

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class RouteRepository(BaseRepository):
    # --- RouteCache ---
    def get_cached(self, radar_from: str, radar_to: str) -> Optional[Tuple[float, float, str]]:
        row = self.db.execute(
            "SELECT distance_km, tmin_hours, route_path FROM RouteCache WHERE radar_from = ? AND radar_to = ?",
            (radar_from, radar_to),
        ).fetchone()
        if row is None:
            return None
        return row["distance_km"], row["tmin_hours"], row["route_path"]

    def touch_cache_hit(self, radar_from: str, radar_to: str) -> None:
        self.db.execute(
            "UPDATE RouteCache SET hit_count = hit_count + 1 WHERE radar_from = ? AND radar_to = ?",
            (radar_from, radar_to),
        )

    def store_cache(self, radar_from: str, radar_to: str, distance_km: float, tmin_hours: float,
                     route_path: str) -> None:
        # See the same explanation in repositories/camera_repository.py:
        # CameraRepository.upsert() (INSERT OR REPLACE -> portable ON
        # CONFLICT DO UPDATE). `hit_count = excluded.hit_count` (=0) on
        # EVERY new caching EXACTLY REPRODUCES the PREVIOUS REPLACE's
        # "delete+write from scratch" behavior (the old hit_count is NOT
        # PRESERVED).
        self.db.execute(
            """INSERT INTO RouteCache
               (radar_from, radar_to, distance_km, tmin_hours, route_path, computed_at, hit_count)
               VALUES (?, ?, ?, ?, ?, ?, 0)
               ON CONFLICT (radar_from, radar_to) DO UPDATE SET
                 distance_km = excluded.distance_km, tmin_hours = excluded.tmin_hours,
                 route_path = excluded.route_path, computed_at = excluded.computed_at,
                 hit_count = excluded.hit_count""",
            (radar_from, radar_to, distance_km, tmin_hours, route_path, now_azt().isoformat()),
        )

    def invalidate_cache(self, radar_from: Optional[str] = None, radar_to: Optional[str] = None) -> None:
        if radar_from and radar_to:
            self.db.execute(
                "DELETE FROM RouteCache WHERE radar_from = ? OR radar_to = ?", (radar_from, radar_to)
            )
        else:
            self.db.execute("DELETE FROM RouteCache")

    # --- RouteHistory ---
    def log_history(self, requested_by: str, radar_from: str, radar_to: str,
                     distance_km: Optional[float], tmin_hours: Optional[float],
                     route_path: Optional[str]) -> None:
        self.db.execute(
            """INSERT INTO RouteHistory
               (requested_by, radar_from, radar_to, distance_km, tmin_hours, route_path, requested_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (requested_by, radar_from, radar_to, distance_km, tmin_hours, route_path,
             now_azt().isoformat()),
        )

    # --- TrafficCondition ---
    def log_traffic(self, radar_from: str, radar_to: str, avg_speed_kmh: Optional[float],
                     density_level: Optional[str]) -> None:
        self.db.execute(
            """INSERT INTO TrafficCondition (radar_from, radar_to, avg_speed_kmh, density_level, recorded_at)
               VALUES (?, ?, ?, ?, ?)""",
            (radar_from, radar_to, avg_speed_kmh, density_level, now_azt().isoformat()),
        )

    def latest_traffic(self, radar_from: str, radar_to: str):
        return self.db.execute(
            """SELECT avg_speed_kmh, density_level, recorded_at FROM TrafficCondition
               WHERE radar_from = ? AND radar_to = ? ORDER BY recorded_at DESC LIMIT 1""",
            (radar_from, radar_to),
        ).fetchone()

    # --- AlternativeRoute ---
    def add_alternative(self, radar_from: str, radar_to: str, route_path: str,
                         distance_km: Optional[float], tmin_hours: Optional[float],
                         priority: int) -> int:
        cur = self.db.execute(
            """INSERT INTO AlternativeRoute
               (radar_from, radar_to, route_path, distance_km, tmin_hours, priority, active)
               VALUES (?, ?, ?, ?, ?, ?, 1)""",
            (radar_from, radar_to, route_path, distance_km, tmin_hours, priority),
        )
        return cur.lastrowid

    def list_alternatives(self, radar_from: str, radar_to: str) -> List[tuple]:
        return self.db.execute(
            """SELECT id, route_path, distance_km, tmin_hours, priority FROM AlternativeRoute
               WHERE radar_from = ? AND radar_to = ? AND active = 1 ORDER BY priority ASC""",
            (radar_from, radar_to),
        ).fetchall()
