"""app/repositories/radar_repository.py — Radar / RadarHealth."""
from typing import List, Optional

from ..models.entities import RadarEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class RadarRepository(BaseRepository):
    # --- Radar ---
    def upsert(self, radar: RadarEntity) -> None:
        # See the same explanation in camera_repository.py:
        # CameraRepository.upsert() — `INSERT OR REPLACE` -> portable
        # `ON CONFLICT DO UPDATE` (no table references Radar with ON
        # DELETE CASCADE, except PendingCrossingCache/RouteCache, which
        # cascade when Radar ITSELF is deleted — this has NO RELATION to
        # Radar being UPDATED — see schema_postgres.sql).
        self.db.execute(
            """INSERT INTO Radar
               (radar_code, road_id, sequence_no, speed_limit, lat, lon,
                status, camera_model, firmware, serial_number, gps_accuracy, direction,
                calibration_date, last_service, active, installed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (radar_code) DO UPDATE SET
                 road_id = excluded.road_id, sequence_no = excluded.sequence_no,
                 speed_limit = excluded.speed_limit, lat = excluded.lat, lon = excluded.lon,
                 status = excluded.status, camera_model = excluded.camera_model,
                 firmware = excluded.firmware, serial_number = excluded.serial_number,
                 gps_accuracy = excluded.gps_accuracy, direction = excluded.direction,
                 calibration_date = excluded.calibration_date, last_service = excluded.last_service,
                 active = excluded.active, installed_at = excluded.installed_at""",
            (radar.radar_code, radar.road_id, radar.sequence_no, radar.speed_limit,
             radar.lat, radar.lon, radar.status, radar.camera_model, radar.firmware,
             radar.serial_number, radar.gps_accuracy, radar.direction, radar.calibration_date,
             radar.last_service, int(radar.active), radar.installed_at),
        )

    def get_by_code(self, radar_code: str) -> Optional[RadarEntity]:
        row = self.db.execute("SELECT * FROM Radar WHERE radar_code = ?", (radar_code,)).fetchone()
        return RadarEntity.from_row(row)

    def list_all(self) -> List[RadarEntity]:
        rows = self.db.execute("SELECT * FROM Radar ORDER BY road_id, sequence_no").fetchall()
        return [RadarEntity.from_row(r) for r in rows]

    def update_status(self, radar_code: str, status: str) -> None:
        self.db.execute("UPDATE Radar SET status = ? WHERE radar_code = ?", (status, radar_code))

    # --- RadarHealth ---
    def log_heartbeat(self, radar_code: str, *, temperature_c: Optional[float] = None,
                       cpu_percent: Optional[float] = None, ram_percent: Optional[float] = None,
                       disk_percent: Optional[float] = None, camera_status: str = "OK",
                       network_status: str = "ONLINE") -> None:
        self.db.execute(
            """INSERT INTO RadarHealth
               (radar_code, temperature_c, cpu_percent, ram_percent, disk_percent,
                camera_status, network_status, last_heartbeat)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (radar_code, temperature_c, cpu_percent, ram_percent, disk_percent,
             camera_status, network_status, now_azt().isoformat()),
        )

    def latest_health(self, radar_code: str):
        return self.db.execute(
            """SELECT temperature_c, cpu_percent, ram_percent, disk_percent,
                      camera_status, network_status, last_heartbeat
               FROM RadarHealth WHERE radar_code = ? ORDER BY last_heartbeat DESC LIMIT 1""",
            (radar_code,),
        ).fetchone()

    def list_unhealthy(self):
        return self.db.execute(
            """SELECT rh.radar_code, rh.camera_status, rh.network_status, rh.last_heartbeat
               FROM RadarHealth rh
               JOIN (SELECT radar_code, MAX(last_heartbeat) AS max_hb FROM RadarHealth
                     GROUP BY radar_code) latest
                 ON latest.radar_code = rh.radar_code AND latest.max_hb = rh.last_heartbeat
               WHERE rh.camera_status != 'OK' OR rh.network_status != 'ONLINE'"""
        ).fetchall()
