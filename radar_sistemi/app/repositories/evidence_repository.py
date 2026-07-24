"""
app/repositories/evidence_repository.py — OCRResult / PhotoMetadata /
EvidenceChain (§11 Evidence Service support).
"""
import json
from typing import List, Optional

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class EvidenceRepository(BaseRepository):
    # --- OCRResult ---
    def insert_ocr_result(self, conn, vehicle_pass_id: int, recognized_plate: Optional[str],
                           confidence: Optional[float], alternative_readings: Optional[List[str]],
                           processed_at_iso: str) -> None:
        conn.execute(
            """INSERT INTO OCRResult
               (vehicle_pass_id, recognized_plate, confidence, alternative_readings, processed_at)
               VALUES (?, ?, ?, ?, ?)""",
            (vehicle_pass_id, recognized_plate, confidence,
             json.dumps(alternative_readings) if alternative_readings else None, processed_at_iso),
        )

    # --- PhotoMetadata ---
    def insert_photo_metadata(self, conn, vehicle_pass_id: int, sha256: Optional[str],
                               file_size_bytes: Optional[int], resolution: Optional[str],
                               exif_json: Optional[str], camera_model: Optional[str],
                               captured_at_iso: str) -> None:
        conn.execute(
            """INSERT INTO PhotoMetadata
               (vehicle_pass_id, sha256, file_size_bytes, resolution, exif_json, camera_model, captured_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (vehicle_pass_id, sha256, file_size_bytes, resolution, exif_json, camera_model, captured_at_iso),
        )

    # --- EvidenceChain ---
    def get_last_chain_hash(self, entity_type: str) -> Optional[str]:
        row = self.db.execute(
            "SELECT content_hash FROM EvidenceChain WHERE entity_type = ? ORDER BY id DESC LIMIT 1",
            (entity_type,),
        ).fetchone()
        return row["content_hash"] if row else None

    def append_chain(self, entity_type: str, entity_id: int, content_hash: str,
                      previous_hash: Optional[str], signature: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO EvidenceChain (entity_type, entity_id, content_hash, previous_hash,
                                           signature, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (entity_type, entity_id, content_hash, previous_hash, signature, now_azt().isoformat()),
        )
        return cur.lastrowid

    def list_chain(self, entity_type: str) -> List[tuple]:
        return self.db.execute(
            "SELECT id, entity_id, content_hash, previous_hash FROM EvidenceChain "
            "WHERE entity_type = ? ORDER BY id ASC",
            (entity_type,),
        ).fetchall()

    # --- ChainOfCustodyLog ---
    def add_custody_event(self, entity_type: str, entity_id: int, actor: str, action: str,
                           notes: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO ChainOfCustodyLog (entity_type, entity_id, actor, action, notes, occurred_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (entity_type, entity_id, actor, action, notes, now_azt().isoformat()),
        )
        return cur.lastrowid

    def get_custody_log(self, entity_type: str, entity_id: int) -> List[tuple]:
        return self.db.execute(
            """SELECT actor, action, notes, occurred_at FROM ChainOfCustodyLog
               WHERE entity_type = ? AND entity_id = ? ORDER BY occurred_at ASC""",
            (entity_type, entity_id),
        ).fetchall()
