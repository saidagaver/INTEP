"""
app/repositories/road_repository.py — Road / RoadSegment / RoadClosure.

The reason these three are combined into ONE repository: all of them
belong to the "road infrastructure" domain and are ALWAYS queried
together (when building a route, RouteService checks RoadSegment, and
RoadClosure if it is closed) — if split into separate repositories,
RouteService would have to DI receive BOTH, a pointless duplication.
"""
from typing import List, Optional, Tuple

from ..models.entities import RoadEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class RoadRepository(BaseRepository):
    # --- Road ---
    def add_road(self, name: str, road_code: Optional[str] = None) -> int:
        with self.db.transaction() as conn:
            cur = conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", (name, road_code))
            road_id = cur.lastrowid
            if road_code is None:
                conn.execute("UPDATE Road SET road_code = ? WHERE id = ?", (f"ROAD-{road_id:04d}", road_id))
        return road_id

    def get_by_id(self, road_id: int) -> Optional[RoadEntity]:
        row = self.db.execute("SELECT * FROM Road WHERE id = ?", (road_id,)).fetchone()
        return RoadEntity.from_row(row)

    def get_by_code(self, road_code: str) -> Optional[RoadEntity]:
        row = self.db.execute("SELECT * FROM Road WHERE road_code = ?", (road_code,)).fetchone()
        return RoadEntity.from_row(row)

    def list_all(self) -> List[RoadEntity]:
        rows = self.db.execute("SELECT * FROM Road ORDER BY id").fetchall()
        return [RoadEntity.from_row(r) for r in rows]

    # --- RoadSegment ---
    def add_segment(self, radar_from: str, radar_to: str, parts: List[Tuple[float, float]]) -> None:
        with self.db.transaction() as conn:
            for sub_distance_km, sub_limit in parts:
                conn.execute(
                    "INSERT INTO RoadSegment (radar_from, radar_to, sub_distance_km, sub_limit) "
                    "VALUES (?, ?, ?, ?)", (radar_from, radar_to, sub_distance_km, sub_limit),
                )
                conn.execute(
                    "INSERT INTO RoadSegment (radar_from, radar_to, sub_distance_km, sub_limit) "
                    "VALUES (?, ?, ?, ?)", (radar_to, radar_from, sub_distance_km, sub_limit),
                )

    def get_segment_parts(self, radar_from: str, radar_to: str) -> List[Tuple[float, float]]:
        rows = self.db.execute(
            "SELECT sub_distance_km, sub_limit FROM RoadSegment WHERE radar_from = ? AND radar_to = ?",
            (radar_from, radar_to),
        ).fetchall()
        return [(r["sub_distance_km"], r["sub_limit"]) for r in rows]

    def list_distinct_pairs(self) -> List[Tuple[str, str]]:
        rows = self.db.execute("SELECT DISTINCT radar_from, radar_to FROM RoadSegment").fetchall()
        return [(r["radar_from"], r["radar_to"]) for r in rows]

    # --- RoadClosure ---
    def add_closure(self, road_id: int, reason: str, created_by: str,
                     radar_from: Optional[str] = None, radar_to: Optional[str] = None,
                     closed_from: Optional[str] = None) -> int:
        closed_from = closed_from or now_azt().isoformat()
        cur = self.db.execute(
            """INSERT INTO RoadClosure (road_id, radar_from, radar_to, reason, closed_from,
                                         closed_to, created_by, created_at)
               VALUES (?, ?, ?, ?, ?, NULL, ?, ?)""",
            (road_id, radar_from, radar_to, reason, closed_from, created_by, now_azt().isoformat()),
        )
        return cur.lastrowid

    def reopen_closure(self, closure_id: int) -> None:
        self.db.execute(
            "UPDATE RoadClosure SET closed_to = ? WHERE id = ? AND closed_to IS NULL",
            (now_azt().isoformat(), closure_id),
        )

    def is_segment_closed(self, radar_from: str, radar_to: str, at_ts: Optional[str] = None) -> bool:
        at_iso = at_ts or now_azt().isoformat()
        row = self.db.execute(
            """SELECT 1 FROM RoadClosure
               WHERE closed_from <= ? AND (closed_to IS NULL OR closed_to > ?)
                 AND (
                      (radar_from = ? AND radar_to = ?) OR (radar_from = ? AND radar_to = ?)
                      OR (radar_from IS NULL AND radar_to IS NULL)
                 ) LIMIT 1""",
            (at_iso, at_iso, radar_from, radar_to, radar_to, radar_from),
        ).fetchone()
        return row is not None
