"""
app/repositories/vehicle_pass_repository.py — VehiclePass / PendingCrossingCache
/ AverageSpeedCalculation.

These three are kept in ONE repository because all of them are part of
the SAME domain operation (a vehicle's crossing between two radars) and
are ALWAYS used together, within the SAME transaction (see
`services/traffic_processing_service.py`).
"""
import sqlite3
from typing import Optional, Tuple

from ..exceptions import DuplicateEntityException
from .base import BaseRepository


class VehiclePassRepository(BaseRepository):
    # --- VehiclePass (this method MUST ONLY be called WITHIN a
    # `db.transaction()` CONTEXT — see TrafficProcessingService, which is
    # why it accepts `conn` as a parameter and does NOT open a NEW
    # transaction itself) ---
    def insert_pass(self, conn, event, idempotency_key: Optional[str] = None) -> int:
        """Phase 1 audit finding: `VehiclePass` had NO dedup key AT ALL —
        a duplicate radar transmission would write the same event a
        SECOND time, creating a DUPLICATE violation. `migrations/0006`
        adds a UNIQUE index (on `idempotency_key` AND `(radar_code,
        plate, ts)`); this method catches SQLite's `IntegrityError` and
        converts it into a structured `DuplicateEntityException` so the
        caller (`TrafficProcessingService`) can handle it
        IDEMPOTENTLY as "already processed" — not as a raw DB error."""
        try:
            cur = conn.execute(
                """INSERT INTO VehiclePass
                   (plate, radar_code, ts, instant_speed, lane_violation, seatbelt_violation,
                    phone_violation, wrong_way_violation, red_light_violation, bus_lane_violation,
                    no_helmet_violation, plate_concealed_violation, photo_path,
                    ocr_confidence, camera_temperature, image_sha256, video_path,
                    processing_time_ms, exposure, brightness, ocr_version, ai_version,
                    idempotency_key)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (event.plate, event.radar_code, event.ts_iso, event.instant_speed,
                 int(event.lane_violation), int(event.seatbelt_violation), int(event.phone_violation),
                 int(event.wrong_way_violation), int(event.red_light_violation), int(event.bus_lane_violation),
                 int(event.no_helmet_violation), int(event.plate_concealed_violation), event.photo_path,
                 event.ocr_confidence, event.camera_temperature, event.image_sha256, event.video_path,
                 event.processing_time_ms, event.exposure, event.brightness, event.ocr_version,
                 event.ai_version, idempotency_key),
            )
        except sqlite3.IntegrityError as exc:
            # PostgreSQL integration validation pass: this CHECK used to
            # be `"UNIQUE constraint failed" not in str(exc)` — tied to
            # SQLite's EXACT, ENGLISH error text (see `database_postgres.
            # py: _reraise_as_sqlite_integrity_error_if_applicable` — the
            # exception TYPE is now `sqlite3.IntegrityError` for both
            # backends, BUT Postgres's OWN text is completely DIFFERENT:
            # "duplicate key value violates unique constraint ..."). When
            # tested against real Postgres, this caused the dedup
            # mechanism to FAIL SILENTLY (since the message didn't
            # match); a case-INSENSITIVE check that relies on the word
            # "unique" appearing in BOTH backends' texts is more
            # PORTABLE (CHECK/FOREIGN KEY error text does NOT contain the
            # word "unique" — neither in SQLite nor in Postgres).
            if "unique" not in str(exc).lower():
                raise  # UNRELATED integrity errors like CHECK/FK are NOT HIDDEN
            raise DuplicateEntityException(
                "VehiclePass",
                idempotency_key or f"radar={event.radar_code} plate={event.plate} ts={event.ts_iso}",
            ) from exc
        return cur.lastrowid

    def get_radar_speed_limit(self, radar_code: str) -> Optional[float]:
        row = self.db.execute("SELECT speed_limit FROM Radar WHERE radar_code = ?", (radar_code,)).fetchone()
        return row["speed_limit"] if row else None

    # --- PendingCrossingCache ---
    def get_pending(self, conn, plate: str) -> Optional[Tuple[str, str]]:
        row = conn.execute(
            "SELECT radar_code, ts FROM PendingCrossingCache WHERE plate = ?", (plate,)
        ).fetchone()
        return (row["radar_code"], row["ts"]) if row else None

    def delete_pending(self, conn, plate: str) -> None:
        conn.execute("DELETE FROM PendingCrossingCache WHERE plate = ?", (plate,))

    def upsert_pending(self, conn, plate: str, radar_code: str, ts_iso: str,
                        photo_path: Optional[str], instant_speed: float) -> None:
        # See the same explanation in repositories/camera_repository.py:
        # CameraRepository.upsert() (INSERT OR REPLACE -> portable ON
        # CONFLICT DO UPDATE, SAME syntax on both backends).
        conn.execute(
            """INSERT INTO PendingCrossingCache (plate, radar_code, ts, photo_path, instant_speed)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (plate) DO UPDATE SET
                 radar_code = excluded.radar_code, ts = excluded.ts,
                 photo_path = excluded.photo_path, instant_speed = excluded.instant_speed""",
            (plate, radar_code, ts_iso, photo_path, instant_speed),
        )

    def delete_stale_pending(self, threshold_iso: str) -> int:
        cur = self.db.execute("DELETE FROM PendingCrossingCache WHERE ts < ?", (threshold_iso,))
        return cur.rowcount

    # --- AverageSpeedCalculation ---
    def log_average_speed(self, conn, plate: str, radar_from: str, radar_to: str, route_path: str,
                           distance_km: float, duration_sec: float, avg_speed: float,
                           limit_used: float, exceeded: bool, created_at_iso: str) -> None:
        conn.execute(
            """INSERT INTO AverageSpeedCalculation
               (plate, radar_from, radar_to, route_path, distance_km, duration_sec,
                avg_speed, limit_used, exceeded, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (plate, radar_from, radar_to, route_path, distance_km, duration_sec, avg_speed,
             limit_used, int(exceeded), created_at_iso),
        )

    def purge_passes_before(self, threshold_iso: str) -> int:
        cur = self.db.execute("DELETE FROM VehiclePass WHERE ts < ?", (threshold_iso,))
        return cur.rowcount

    def purge_avg_speed_before(self, threshold_iso: str) -> int:
        cur = self.db.execute("DELETE FROM AverageSpeedCalculation WHERE created_at < ?", (threshold_iso,))
        return cur.rowcount
