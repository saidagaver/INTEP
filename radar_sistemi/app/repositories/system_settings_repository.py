"""app/repositories/system_settings_repository.py — SystemSettings."""
from typing import List, Optional

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class SystemSettingsRepository(BaseRepository):
    def get(self, key: str) -> Optional[str]:
        row = self.db.execute("SELECT setting_value FROM SystemSettings WHERE setting_key = ?", (key,)).fetchone()
        return row["setting_value"] if row else None

    def set(self, key: str, value: str, description: Optional[str], updated_by: str) -> None:
        self.db.execute(
            """INSERT INTO SystemSettings (setting_key, setting_value, description, updated_at, updated_by)
               VALUES (?, ?, COALESCE(?, (SELECT description FROM SystemSettings WHERE setting_key = ?)), ?, ?)
               ON CONFLICT(setting_key) DO UPDATE SET
                   setting_value = excluded.setting_value,
                   description   = COALESCE(excluded.description, SystemSettings.description),
                   updated_at    = excluded.updated_at,
                   updated_by    = excluded.updated_by""",
            (key, value, description, key, now_azt().isoformat(), updated_by),
        )

    def seed_if_absent(self, key: str, value: str, description: str) -> None:
        if self.get(key) is None:
            self.db.execute(
                """INSERT INTO SystemSettings (setting_key, setting_value, description, updated_at, updated_by)
                   VALUES (?, ?, ?, ?, 'system')""",
                (key, value, description, now_azt().isoformat()),
            )

    def list_all(self) -> List[tuple]:
        return self.db.execute(
            "SELECT setting_key, setting_value, description, updated_at, updated_by FROM SystemSettings ORDER BY setting_key"
        ).fetchall()
