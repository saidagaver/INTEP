"""app/repositories/law_repository.py — LawArticle (Version Engine, §8)."""
from datetime import datetime
from typing import List, Optional

from ..models.entities import LawArticleEntity
from .base import BaseRepository


class LawRepository(BaseRepository):
    def get_seed_existing(self, code: str) -> bool:
        row = self.db.execute(
            "SELECT 1 FROM LawArticle WHERE code = ? AND effective_to IS NULL", (code,)
        ).fetchone()
        return row is not None

    def insert_seed(self, code: str, article_no: str, description: str, fine_amount: float,
                     penalty_points: int, effective_from: str, checksum: str) -> None:
        self.db.execute(
            """INSERT INTO LawArticle
               (code, article_no, description, fine_amount, penalty_points,
                effective_from, effective_to, sha256_checksum, change_reason)
               VALUES (?, ?, ?, ?, ?, ?, NULL, ?, 'ilkin (seed) versiya')""",
            (code, article_no, description, fine_amount, penalty_points, effective_from, checksum),
        )

    def get_effective(self, code: str, at_ts: Optional[datetime] = None) -> Optional[LawArticleEntity]:
        from ..utils.datetime_utils import now_azt
        at_iso = (at_ts or now_azt()).isoformat()
        row = self.db.execute(
            """SELECT * FROM LawArticle
               WHERE code = ? AND effective_from <= ?
                 AND (effective_to IS NULL OR effective_to > ?)
               ORDER BY effective_from DESC LIMIT 1""",
            (code, at_iso, at_iso),
        ).fetchone()
        return LawArticleEntity.from_row(row)

    def get_open_version_id(self, code: str) -> Optional[int]:
        row = self.db.execute(
            "SELECT id FROM LawArticle WHERE code = ? AND effective_to IS NULL", (code,)
        ).fetchone()
        return row["id"] if row else None

    def close_open_version(self, code: str, effective_to: str) -> None:
        self.db.execute(
            "UPDATE LawArticle SET effective_to = ? WHERE code = ? AND effective_to IS NULL",
            (effective_to, code),
        )

    def insert_new_version(self, entity: LawArticleEntity) -> int:
        cur = self.db.execute(
            """INSERT INTO LawArticle
               (code, article_no, description, fine_amount, penalty_points,
                effective_from, effective_to, approved_by, approved_date, gazette_number,
                source_document, sha256_checksum, change_reason, previous_version_id, next_version_id)
               VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, NULL)""",
            (entity.code, entity.article_no, entity.description, entity.fine_amount,
             entity.penalty_points, entity.effective_from, entity.approved_by, entity.approved_date,
             entity.gazette_number, entity.source_document, entity.sha256_checksum,
             entity.change_reason, entity.previous_version_id),
        )
        return cur.lastrowid

    def link_next_version(self, old_id: int, new_id: int) -> None:
        self.db.execute("UPDATE LawArticle SET next_version_id = ? WHERE id = ?", (new_id, old_id))

    def get_version_chain(self, code: str) -> List[LawArticleEntity]:
        rows = self.db.execute(
            "SELECT * FROM LawArticle WHERE code = ? ORDER BY effective_from ASC", (code,)
        ).fetchall()
        return [LawArticleEntity.from_row(r) for r in rows]

    def amend_transactional(self, entity: LawArticleEntity) -> int:
        """Performs all the 'close the old one + write the new one + link
        the chain' steps in a SINGLE transaction (§2: NO manual commit)."""
        with self.db.transaction() as conn:
            old_row = conn.execute(
                "SELECT id FROM LawArticle WHERE code = ? AND effective_to IS NULL", (entity.code,)
            ).fetchone()
            old_id = old_row["id"] if old_row else None

            conn.execute(
                "UPDATE LawArticle SET effective_to = ? WHERE code = ? AND effective_to IS NULL",
                (entity.effective_from, entity.code),
            )
            cur = conn.execute(
                """INSERT INTO LawArticle
                   (code, article_no, description, fine_amount, penalty_points,
                    effective_from, effective_to, approved_by, approved_date, gazette_number,
                    source_document, sha256_checksum, change_reason, previous_version_id, next_version_id)
                   VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, NULL)""",
                (entity.code, entity.article_no, entity.description, entity.fine_amount,
                 entity.penalty_points, entity.effective_from, entity.approved_by,
                 entity.approved_date, entity.gazette_number, entity.source_document,
                 entity.sha256_checksum, entity.change_reason, old_id),
            )
            new_id = cur.lastrowid
            if old_id is not None:
                conn.execute("UPDATE LawArticle SET next_version_id = ? WHERE id = ?", (new_id, old_id))
        return new_id
