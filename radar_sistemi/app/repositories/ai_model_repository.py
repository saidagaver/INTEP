"""app/repositories/ai_model_repository.py — v5.2: AIModel Registry + Lifecycle
(VOLUME I §8.10)."""
from typing import List, Optional

from ..models.national_entities import AIModelEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class AIModelRepository(BaseRepository):
    def register(self, name: str, version: str, category: str, registered_by: str,
                 notes: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO AIModel (name, version, category, status, registered_by, registered_at, notes)
               VALUES (?, ?, ?, 'REGISTERED', ?, ?, ?)""",
            (name, version, category, registered_by, now_azt().isoformat(), notes),
        )
        return cur.lastrowid

    def get_by_id(self, model_id: int) -> Optional[AIModelEntity]:
        row = self.db.execute("SELECT * FROM AIModel WHERE id = ?", (model_id,)).fetchone()
        return AIModelEntity.from_row(row)

    def set_status(self, model_id: int, status: str) -> None:
        self.db.execute("UPDATE AIModel SET status = ? WHERE id = ?", (status, model_id))

    def record_approval(self, model_id: int, approved_by: str) -> None:
        self.db.execute(
            "UPDATE AIModel SET status = 'APPROVED', approved_by = ?, approved_at = ? WHERE id = ?",
            (approved_by, now_azt().isoformat(), model_id),
        )

    def record_deployment(self, model_id: int) -> None:
        self.db.execute(
            "UPDATE AIModel SET status = 'PRODUCTION', deployed_at = ? WHERE id = ?",
            (now_azt().isoformat(), model_id),
        )

    def record_retirement(self, model_id: int) -> None:
        self.db.execute(
            "UPDATE AIModel SET status = 'RETIRED', retired_at = ? WHERE id = ?",
            (now_azt().isoformat(), model_id),
        )

    def list_by_status(self, status: str) -> List[AIModelEntity]:
        rows = self.db.execute("SELECT * FROM AIModel WHERE status = ? ORDER BY id", (status,)).fetchall()
        return [AIModelEntity.from_row(r) for r in rows]

    def get_production_model_for_category(self, category: str) -> Optional[AIModelEntity]:
        row = self.db.execute(
            "SELECT * FROM AIModel WHERE category = ? AND status = 'PRODUCTION' ORDER BY deployed_at DESC LIMIT 1",
            (category,),
        ).fetchone()
        return AIModelEntity.from_row(row)
