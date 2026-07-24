"""app/repositories/notification_repository.py — NotificationLog (§13)."""
from typing import Optional

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class NotificationRepository(BaseRepository):
    def create(self, channel: str, recipient: str, message: str, subject: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO NotificationLog (channel, recipient, subject, message, status,
                                             attempts, created_at)
               VALUES (?, ?, ?, ?, 'PENDING', 0, ?)""",
            (channel, recipient, subject, message, now_azt().isoformat()),
        )
        return cur.lastrowid

    def mark_attempt(self, notification_id: int, success: bool, error: Optional[str] = None) -> None:
        if success:
            self.db.execute(
                "UPDATE NotificationLog SET status = 'SENT', attempts = attempts + 1, sent_at = ? WHERE id = ?",
                (now_azt().isoformat(), notification_id),
            )
        else:
            self.db.execute(
                "UPDATE NotificationLog SET status = 'FAILED', attempts = attempts + 1, last_error = ? WHERE id = ?",
                (error, notification_id),
            )

    def get(self, notification_id: int):
        return self.db.execute("SELECT * FROM NotificationLog WHERE id = ?", (notification_id,)).fetchone()
