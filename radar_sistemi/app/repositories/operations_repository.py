"""app/repositories/operations_repository.py — v5.2: Incident / Alert
Correlation / Operator Shift / Operational Command (NOCCP, VOLUME IV §51)."""
from typing import List, Optional

from ..models.national_entities import IncidentEntity, OperationalCommandEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class OperationsRepository(BaseRepository):
    # --- Incident Lifecycle ---
    def create_incident(self, title: str, category: str, priority: str,
                         source_component: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO Incident (title, category, priority, status, source_component, detected_at)
               VALUES (?, ?, ?, 'DETECTED', ?, ?)""",
            (title, category, priority, source_component, now_azt().isoformat()),
        )
        return cur.lastrowid

    def get_incident(self, incident_id: int) -> Optional[IncidentEntity]:
        row = self.db.execute("SELECT * FROM Incident WHERE id = ?", (incident_id,)).fetchone()
        return IncidentEntity.from_row(row)

    def classify(self, incident_id: int, category: str, priority: str) -> None:
        self.db.execute(
            "UPDATE Incident SET status = 'CLASSIFIED', category = ?, priority = ?, classified_at = ? WHERE id = ?",
            (category, priority, now_azt().isoformat(), incident_id),
        )

    def assign(self, incident_id: int, assigned_to: str) -> None:
        self.db.execute(
            "UPDATE Incident SET status = 'ASSIGNED', assigned_to = ?, assigned_at = ? WHERE id = ?",
            (assigned_to, now_azt().isoformat(), incident_id),
        )

    def start_response(self, incident_id: int) -> None:
        self.db.execute(
            "UPDATE Incident SET status = 'RESPONDING', response_started_at = ? WHERE id = ?",
            (now_azt().isoformat(), incident_id),
        )

    def resolve(self, incident_id: int, root_cause: str) -> None:
        self.db.execute(
            "UPDATE Incident SET status = 'RESOLVED', resolved_at = ?, root_cause = ? WHERE id = ?",
            (now_azt().isoformat(), root_cause, incident_id),
        )

    def review(self, incident_id: int) -> None:
        self.db.execute(
            "UPDATE Incident SET status = 'REVIEWED', reviewed_at = ? WHERE id = ?",
            (now_azt().isoformat(), incident_id),
        )

    def list_open(self) -> List[IncidentEntity]:
        rows = self.db.execute(
            "SELECT * FROM Incident WHERE status NOT IN ('RESOLVED', 'REVIEWED') ORDER BY priority, detected_at"
        ).fetchall()
        return [IncidentEntity.from_row(r) for r in rows]

    def list_recent_by_component(self, source_component: str, since_iso: str) -> List[IncidentEntity]:
        rows = self.db.execute(
            "SELECT * FROM Incident WHERE source_component = ? AND detected_at >= ? ORDER BY detected_at",
            (source_component, since_iso),
        ).fetchall()
        return [IncidentEntity.from_row(r) for r in rows]

    # --- Alert Correlation ---
    def create_correlation_group(self, root_cause_hint: Optional[str] = None) -> int:
        cur = self.db.execute(
            "INSERT INTO AlertCorrelationGroup (root_cause_hint, created_at) VALUES (?, ?)",
            (root_cause_hint, now_azt().isoformat()),
        )
        return cur.lastrowid

    def link_incident_to_group(self, incident_id: int, group_id: int) -> None:
        # See the same explanation in repositories/role_repository.py
        # (INSERT OR IGNORE -> portable ON CONFLICT DO NOTHING).
        self.db.execute(
            "INSERT INTO IncidentCorrelation (incident_id, group_id) VALUES (?, ?) "
            "ON CONFLICT (incident_id, group_id) DO NOTHING",
            (incident_id, group_id),
        )

    def get_group_incidents(self, group_id: int) -> List[IncidentEntity]:
        rows = self.db.execute(
            """SELECT i.* FROM Incident i JOIN IncidentCorrelation ic ON ic.incident_id = i.id
               WHERE ic.group_id = ?""",
            (group_id,),
        ).fetchall()
        return [IncidentEntity.from_row(r) for r in rows]

    # --- Operator Shift ---
    def start_shift(self, username: str, region: Optional[str], responsibility_area: Optional[str]) -> int:
        cur = self.db.execute(
            """INSERT INTO OperatorShift (username, region, shift_start, responsibility_area)
               VALUES (?, ?, ?, ?)""",
            (username, region, now_azt().isoformat(), responsibility_area),
        )
        return cur.lastrowid

    def end_shift(self, shift_id: int) -> None:
        self.db.execute("UPDATE OperatorShift SET shift_end = ? WHERE id = ?",
                         (now_azt().isoformat(), shift_id))

    def get_active_shift(self, username: str) -> Optional[tuple]:
        return self.db.execute(
            "SELECT * FROM OperatorShift WHERE username = ? AND shift_end IS NULL ORDER BY shift_start DESC LIMIT 1",
            (username,),
        ).fetchone()

    # --- Operational Command (maker-checker) ---
    def request_command(self, command_type: str, target: str, requested_by: str) -> int:
        cur = self.db.execute(
            """INSERT INTO OperationalCommand (command_type, target, requested_by, requested_at, status)
               VALUES (?, ?, ?, ?, 'REQUESTED')""",
            (command_type, target, requested_by, now_azt().isoformat()),
        )
        return cur.lastrowid

    def get_command(self, command_id: int) -> Optional[OperationalCommandEntity]:
        row = self.db.execute("SELECT * FROM OperationalCommand WHERE id = ?", (command_id,)).fetchone()
        return OperationalCommandEntity.from_row(row)

    def approve_command(self, command_id: int, approved_by: str) -> None:
        self.db.execute(
            "UPDATE OperationalCommand SET status = 'APPROVED', approved_by = ?, approved_at = ? WHERE id = ?",
            (approved_by, now_azt().isoformat(), command_id),
        )

    def reject_command(self, command_id: int) -> None:
        self.db.execute("UPDATE OperationalCommand SET status = 'REJECTED' WHERE id = ?", (command_id,))

    def record_execution(self, command_id: int, result: str, success: bool) -> None:
        self.db.execute(
            "UPDATE OperationalCommand SET status = ?, executed_at = ?, result = ? WHERE id = ?",
            ("EXECUTED" if success else "FAILED", now_azt().isoformat(), result, command_id),
        )
