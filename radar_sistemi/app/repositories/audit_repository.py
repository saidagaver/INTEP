"""
app/repositories/audit_repository.py — AuditLog.

Audit is immutable:
  - Each row carries a `previous_hash` referencing the PRECEDING row's
    `record_hash` (the SAME hash-chain logic as EvidenceChain) — see
    `AuditService.verify_integrity()`.
  - UPDATE/DELETE on the `AuditLog` table is REJECTED AT THE DB LEVEL by
    the SQLite triggers in migrations/0003 — so this repository NEVER
    writes `UPDATE`/`DELETE FROM AuditLog` (`purge_before()` does not
    exist here — see the `RetentionService` note: audit
    records are EXCLUDED from the retention policy).
"""
from typing import List, Optional

from ..core.db_protocol import RowLike
from ..utils.datetime_utils import now_azt
from ..utils.hash_utils import sha256_hex
from .base import BaseRepository


class AuditRepository(BaseRepository):
    def _get_last_hash(self) -> Optional[str]:
        row = self.db.execute("SELECT record_hash FROM AuditLog ORDER BY id DESC LIMIT 1").fetchone()
        return row["record_hash"] if row else None

    def insert(self, actor: str, action: str, details: str = "", *, ip: Optional[str] = None,
               browser: Optional[str] = None, device: Optional[str] = None,
               session_id: Optional[str] = None, request_id: Optional[str] = None,
               before_value: Optional[str] = None, after_value: Optional[str] = None,
               success: bool = True, duration_ms: Optional[float] = None,
               error_code: Optional[str] = None, stack_trace: Optional[str] = None) -> None:
        ts = now_azt().isoformat()
        previous_hash = self._get_last_hash()
        record_hash = sha256_hex(ts, actor, action, details, before_value, after_value,
                                  int(success), previous_hash)
        self.db.execute(
            """INSERT INTO AuditLog
               (ts, actor, action, details, ip, browser, device, session_id, request_id,
                before_value, after_value, success, duration_ms, error_code, stack_trace,
                record_hash, previous_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, actor, action, details, ip, browser, device, session_id,
             request_id, before_value, after_value, int(success), duration_ms, error_code,
             stack_trace, record_hash, previous_hash),
        )

    def list_by_action(self, actions: List[str]) -> List[RowLike]:
        placeholders = ", ".join("?" for _ in actions)
        return self.db.execute(
            f"SELECT ts, actor, action, details FROM AuditLog WHERE action IN ({placeholders}) ORDER BY id",
            tuple(actions),
        ).fetchall()

    def list_all_for_verification(self) -> List[RowLike]:
        """Returns ALL rows (in id order) for `verify_integrity()` —
        together with all the fields needed to RECOMPUTE each row's own
        hash."""
        return self.db.execute(
            """SELECT id, ts, actor, action, details, before_value, after_value, success,
                      record_hash, previous_hash
               FROM AuditLog ORDER BY id ASC"""
        ).fetchall()
