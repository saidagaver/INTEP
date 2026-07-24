"""app/repositories/data_governance_repository.py — v5.2: DataCatalogEntry
/ DataQualityIssue / KeyRotationLog (VOLUME I §7, VOLUME IV §22)."""
from typing import List, Optional

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class DataGovernanceRepository(BaseRepository):
    # --- Data Catalog ---
    def upsert_catalog_entry(self, table_name: str, column_name: Optional[str], business_name: str,
                              description: str, data_owner: str, classification: str) -> None:
        self.db.execute(
            """INSERT INTO DataCatalogEntry (table_name, column_name, business_name, description,
                                              data_owner, classification, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(table_name, column_name) DO UPDATE SET
                   business_name = excluded.business_name, description = excluded.description,
                   data_owner = excluded.data_owner, classification = excluded.classification,
                   updated_at = excluded.updated_at""",
            (table_name, column_name, business_name, description, data_owner, classification,
             now_azt().isoformat()),
        )

    def list_catalog(self) -> List[tuple]:
        return self.db.execute("SELECT * FROM DataCatalogEntry ORDER BY table_name, column_name").fetchall()

    def get_owner(self, table_name: str) -> Optional[str]:
        row = self.db.execute(
            "SELECT data_owner FROM DataCatalogEntry WHERE table_name = ? AND column_name IS NULL",
            (table_name,),
        ).fetchone()
        return row["data_owner"] if row else None

    # --- Data Quality ---
    def report_issue(self, table_name: str, issue_type: str, details: str,
                      record_id: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO DataQualityIssue (table_name, record_id, issue_type, details,
                                              detected_at, resolved)
               VALUES (?, ?, ?, ?, ?, 0)""",
            (table_name, record_id, issue_type, details, now_azt().isoformat()),
        )
        return cur.lastrowid

    def list_open_issues(self, table_name: Optional[str] = None) -> List[tuple]:
        if table_name:
            return self.db.execute(
                "SELECT * FROM DataQualityIssue WHERE resolved = 0 AND table_name = ? ORDER BY detected_at",
                (table_name,),
            ).fetchall()
        return self.db.execute(
            "SELECT * FROM DataQualityIssue WHERE resolved = 0 ORDER BY detected_at"
        ).fetchall()

    def resolve_issue(self, issue_id: int) -> None:
        self.db.execute(
            "UPDATE DataQualityIssue SET resolved = 1, resolved_at = ? WHERE id = ?",
            (now_azt().isoformat(), issue_id),
        )

    # --- Key Rotation (KMS) ---
    def log_key_rotation(self, key_purpose: str, rotated_by: str, old_fingerprint: Optional[str],
                         new_fingerprint: str) -> int:
        cur = self.db.execute(
            """INSERT INTO KeyRotationLog (key_purpose, rotated_by, rotated_at, old_key_fingerprint,
                                            new_key_fingerprint)
               VALUES (?, ?, ?, ?, ?)""",
            (key_purpose, rotated_by, now_azt().isoformat(), old_fingerprint, new_fingerprint),
        )
        return cur.lastrowid

    def list_rotation_history(self, key_purpose: str) -> List[tuple]:
        return self.db.execute(
            "SELECT * FROM KeyRotationLog WHERE key_purpose = ? ORDER BY rotated_at DESC", (key_purpose,)
        ).fetchall()
