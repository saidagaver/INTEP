"""app/repositories/camera_repository.py — v5.2: Camera / CameraHealth
(parallel to Radar, VOLUME I §1.4)."""
from typing import List, Optional

from ..models.national_entities import CameraEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class CameraRepository(BaseRepository):
    def upsert(self, camera: CameraEntity) -> None:
        # PostgreSQL integration validation pass (see docs/postgres-
        # migration.md §3.1): `INSERT OR REPLACE` is SPECIFIC TO SQLite
        # (Postgres does NOT accept it). `INSERT ... ON CONFLICT (...) DO
        # UPDATE SET ...` ("upsert") is supported with the SAME syntax on
        # BOTH backends (SQLite >= 3.24, ANY PostgreSQL version) — no
        # migration is NEEDED. The semantics are DELIBERATELY DIFFERENT
        # (REPLACE deletes+rewrites, this updates IN PLACE) — this is SAFE
        # for Camera (no table references Camera with ON DELETE CASCADE,
        # see schema_postgres.sql).
        self.db.execute(
            """INSERT INTO Camera
               (camera_code, road_id, radar_code, purpose, manufacturer, model, firmware,
                ip_address, lat, lon, status, active, installed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (camera_code) DO UPDATE SET
                 road_id = excluded.road_id, radar_code = excluded.radar_code,
                 purpose = excluded.purpose, manufacturer = excluded.manufacturer,
                 model = excluded.model, firmware = excluded.firmware,
                 ip_address = excluded.ip_address, lat = excluded.lat, lon = excluded.lon,
                 status = excluded.status, active = excluded.active,
                 installed_at = excluded.installed_at""",
            (camera.camera_code, camera.road_id, camera.radar_code, camera.purpose,
             camera.manufacturer, camera.model, camera.firmware, camera.ip_address,
             camera.lat, camera.lon, camera.status, int(camera.active), camera.installed_at),
        )

    def get_by_code(self, camera_code: str) -> Optional[CameraEntity]:
        row = self.db.execute("SELECT * FROM Camera WHERE camera_code = ?", (camera_code,)).fetchone()
        return CameraEntity.from_row(row)

    def list_all(self) -> List[CameraEntity]:
        rows = self.db.execute("SELECT * FROM Camera ORDER BY camera_code").fetchall()
        return [CameraEntity.from_row(r) for r in rows]

    def update_status(self, camera_code: str, status: str) -> None:
        self.db.execute("UPDATE Camera SET status = ? WHERE camera_code = ?", (status, camera_code))

    def log_heartbeat(self, camera_code: str, *, temperature_c: Optional[float] = None,
                       stream_status: str = "OK", network_status: str = "ONLINE") -> None:
        self.db.execute(
            """INSERT INTO CameraHealth (camera_code, temperature_c, stream_status, network_status,
                                          last_heartbeat)
               VALUES (?, ?, ?, ?, ?)""",
            (camera_code, temperature_c, stream_status, network_status, now_azt().isoformat()),
        )

    def list_unhealthy(self):
        return self.db.execute(
            """SELECT ch.camera_code, ch.stream_status, ch.network_status, ch.last_heartbeat
               FROM CameraHealth ch
               JOIN (SELECT camera_code, MAX(last_heartbeat) AS max_hb FROM CameraHealth
                     GROUP BY camera_code) latest
                 ON latest.camera_code = ch.camera_code AND latest.max_hb = ch.last_heartbeat
               WHERE ch.stream_status != 'OK' OR ch.network_status != 'ONLINE'"""
        ).fetchall()
