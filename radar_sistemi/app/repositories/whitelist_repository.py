"""app/repositories/whitelist_repository.py — Whitelist (government-owned plates)."""

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class WhitelistRepository(BaseRepository):
    def add(self, plate: str, reason: str = "") -> None:
        # See the same explanation in repositories/camera_repository.py:
        # CameraRepository.upsert() (INSERT OR REPLACE -> portable ON
        # CONFLICT DO UPDATE, SAME syntax on both backends).
        self.db.execute(
            """INSERT INTO Whitelist (plate, reason, added_at) VALUES (?, ?, ?)
               ON CONFLICT (plate) DO UPDATE SET
                 reason = excluded.reason, added_at = excluded.added_at""",
            (plate, reason, now_azt().isoformat()),
        )

    def is_whitelisted(self, plate: str) -> bool:
        return self.db.execute("SELECT 1 FROM Whitelist WHERE plate = ?", (plate,)).fetchone() is not None

    def remove(self, plate: str) -> None:
        self.db.execute("DELETE FROM Whitelist WHERE plate = ?", (plate,))
