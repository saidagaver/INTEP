"""app/repositories/violation_repository.py — Violation."""
from typing import List, Optional

from ..core.database import QueryBuilder
from ..models.entities import ViolationEntity
from .base import BaseRepository

# Phase 1 audit finding: `list_all(order_by=...)` and `update_lifecycle(**fields)`
# used to place the caller-supplied column name directly into SQL via an
# f-string (a formal SQL Injection RISK — while the current call sites were
# safe, the signature INVITED a future caller to pass unsanitized input).
# Now BOTH methods only accept column names from these whitelists — an
# unknown name raises `ValueError`.
_ORDER_BY_ALLOWED_COLUMNS = {"id", "plate", "occurred_at", "created_at", "status"}
_LIFECYCLE_ALLOWED_FIELDS = {
    "status", "review_notes", "appeal_reason", "appeal_filed_at",
    "decision", "reviewed_by", "reviewed_at", "cancel_reason",
}


class ViolationRepository(BaseRepository):
    def create(self, v: ViolationEntity) -> int:
        cur = self.db.execute(
            """INSERT INTO Violation
               (plate, violation_type, radar_from, radar_to, route_path, distance_km,
                duration_sec, measured_speed, limit_used, law_code, fine_amount, penalty_points,
                is_exempt, photo_path, occurred_at, created_at, status, hash)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (v.plate, v.violation_type, v.radar_from, v.radar_to, v.route_path, v.distance_km,
             v.duration_sec, v.measured_speed, v.limit_used, v.law_code, v.fine_amount,
             v.penalty_points, int(v.is_exempt), v.photo_path, v.occurred_at, v.created_at,
             v.status, v.hash),
        )
        return cur.lastrowid

    def get_by_id(self, violation_id: int) -> Optional[ViolationEntity]:
        row = self.db.execute("SELECT * FROM Violation WHERE id = ?", (violation_id,)).fetchone()
        return ViolationEntity.from_row(row)

    def list_by_plate(self, plate: str) -> List[ViolationEntity]:
        rows = self.db.execute(
            "SELECT * FROM Violation WHERE plate = ? ORDER BY occurred_at", (plate,)
        ).fetchall()
        return [ViolationEntity.from_row(r) for r in rows]

    def count_active_by_plate_since(self, plate: str, since_iso: str) -> int:
        """For repeat-offender evaluation: how many ACTIVE (not cancelled)
        violations `plate` has had since `since_iso`."""
        row = self.db.execute(
            """SELECT COUNT(*) AS cnt FROM Violation
               WHERE plate = ? AND occurred_at >= ? AND status != 'CANCELLED'""",
            (plate, since_iso),
        ).fetchone()
        return row["cnt"]

    def list_all(self, order_by: str = "id") -> List[ViolationEntity]:
        column = order_by[:-5] if order_by.endswith(" DESC") else order_by
        if column not in _ORDER_BY_ALLOWED_COLUMNS:
            raise ValueError(f"Unknown order_by column: {order_by!r}")
        sql, params = QueryBuilder("Violation").select("*").order_by(order_by).build()
        rows = self.db.execute(sql, params).fetchall()
        return [ViolationEntity.from_row(r) for r in rows]

    # --- Paginated reading — for the HTTP API layer (see
    # `api/routers/violations.py`). Unlike `list_all()`/`list_by_plate()`,
    # it passes LIMIT/OFFSET DIRECTLY to SQL (NOT loading all rows into
    # memory and slicing in PYTHON) — this is MANDATORY at 1200+ radar
    # scale on a table with millions of rows.
    def list_page(self, limit: int, offset: int) -> List[ViolationEntity]:
        rows = self.db.execute(
            "SELECT * FROM Violation ORDER BY occurred_at DESC LIMIT ? OFFSET ?", (limit, offset),
        ).fetchall()
        return [ViolationEntity.from_row(r) for r in rows]

    def list_page_by_plate(self, plate: str, limit: int, offset: int) -> List[ViolationEntity]:
        rows = self.db.execute(
            "SELECT * FROM Violation WHERE plate = ? ORDER BY occurred_at DESC LIMIT ? OFFSET ?",
            (plate, limit, offset),
        ).fetchall()
        return [ViolationEntity.from_row(r) for r in rows]

    def count_all(self) -> int:
        return self.db.execute("SELECT COUNT(*) AS c FROM Violation").fetchone()["c"]

    def count_by_plate(self, plate: str) -> int:
        return self.db.execute("SELECT COUNT(*) AS c FROM Violation WHERE plate = ?", (plate,)).fetchone()["c"]

    def update_lifecycle(self, violation_id: int, **fields) -> None:
        """`fields`: any subset of status/review_notes/appeal_reason/
        appeal_filed_at/decision/reviewed_by/reviewed_at/cancel_reason."""
        if not fields:
            return
        unknown = set(fields) - _LIFECYCLE_ALLOWED_FIELDS
        if unknown:
            raise ValueError(f"update_lifecycle: unknown field(s): {sorted(unknown)}")
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        params = list(fields.values()) + [violation_id]
        self.db.execute(f"UPDATE Violation SET {set_clause} WHERE id = ?", tuple(params))

    def purge_before(self, threshold_iso: str) -> int:
        cur = self.db.execute("DELETE FROM Violation WHERE occurred_at < ?", (threshold_iso,))
        return cur.rowcount
