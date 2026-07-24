"""app/repositories/cv_repository.py — v5.2: CVDetectionEvent / AIFeedbackRecord
(VOLUME I §1.5-1.9, §7.11 — Computer Vision + Human Review + AI Feedback)."""
from typing import List, Optional

from ..core.db_protocol import RowLike
from ..models.national_entities import CVDetectionEventEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class CVRepository(BaseRepository):
    def create_event(self, camera_code: str, event_type: str, confidence: float,
                      evidence_hash: str, plate_candidate: Optional[str] = None,
                      ai_model_id: Optional[int] = None, detected_at: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO CVDetectionEvent
               (camera_code, event_type, plate_candidate, confidence, ai_model_id, detected_at,
                evidence_hash, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING_REVIEW')""",
            (camera_code, event_type, plate_candidate, confidence, ai_model_id,
             detected_at or now_azt().isoformat(), evidence_hash),
        )
        return cur.lastrowid

    def get_by_id(self, event_id: int) -> Optional[CVDetectionEventEntity]:
        row = self.db.execute("SELECT * FROM CVDetectionEvent WHERE id = ?", (event_id,)).fetchone()
        return CVDetectionEventEntity.from_row(row)

    def list_pending_review(self) -> List[CVDetectionEventEntity]:
        rows = self.db.execute(
            "SELECT * FROM CVDetectionEvent WHERE status = 'PENDING_REVIEW' ORDER BY detected_at"
        ).fetchall()
        return [CVDetectionEventEntity.from_row(r) for r in rows]

    def record_review_decision(self, event_id: int, reviewed_by: str, decision: str) -> None:
        new_status = "APPROVED" if decision == "APPROVED" else "REJECTED"
        self.db.execute(
            """UPDATE CVDetectionEvent SET status = ?, reviewed_by = ?, reviewed_at = ?,
                                            review_decision = ? WHERE id = ?""",
            (new_status, reviewed_by, now_azt().isoformat(), decision, event_id),
        )

    def record_supervisor_approval(self, event_id: int, supervisor: str) -> None:
        self.db.execute(
            "UPDATE CVDetectionEvent SET supervisor_approved_by = ?, supervisor_approved_at = ? WHERE id = ?",
            (supervisor, now_azt().isoformat(), event_id),
        )

    def link_violation(self, event_id: int, violation_id: int) -> None:
        self.db.execute("UPDATE CVDetectionEvent SET violation_id = ? WHERE id = ?", (violation_id, event_id))

    def escalate(self, event_id: int) -> None:
        self.db.execute("UPDATE CVDetectionEvent SET status = 'ESCALATED' WHERE id = ?", (event_id,))

    # --- AIFeedbackRecord ---
    def add_feedback(self, cv_detection_event_id: int, original_prediction: str,
                      corrected_label: Optional[str], reviewer: str) -> int:
        cur = self.db.execute(
            """INSERT INTO AIFeedbackRecord (cv_detection_event_id, original_prediction,
                                              corrected_label, reviewer, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (cv_detection_event_id, original_prediction, corrected_label, reviewer, now_azt().isoformat()),
        )
        return cur.lastrowid

    def list_feedback_for_retraining(self, limit: int = 1000) -> List[tuple]:
        return self.db.execute(
            "SELECT * FROM AIFeedbackRecord ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()

    # --- Drift analysis (Phase 2D) ---
    def list_reviewed_events_for_model(self, ai_model_id: int, limit: int = 200) -> List[RowLike]:
        """Returns events belonging to the given model that have already
        been REVIEWED by a HUMAN (APPROVED/REJECTED), starting from the
        MOST RECENT — raw material for drift analysis. PENDING_REVIEW/
        ESCALATED are excluded, since there is NO human decision for them
        yet."""
        return self.db.execute(
            """SELECT confidence, status, detected_at FROM CVDetectionEvent
               WHERE ai_model_id = ? AND status IN ('APPROVED', 'REJECTED')
               ORDER BY detected_at DESC LIMIT ?""",
            (ai_model_id, limit),
        ).fetchall()
