"""app/repositories/iag_repository.py — v5.2: Identity & Access Governance
— JIT/Break-Glass/Access Certification/PAM (VOLUME IV §21)."""
import json
from typing import List

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class IAGRepository(BaseRepository):
    # --- JIT Access ---
    def grant_jit_access(self, username: str, permission_name: str, justification: str,
                          granted_by: str, ttl_minutes: int) -> int:
        from datetime import timedelta
        now = now_azt()
        cur = self.db.execute(
            """INSERT INTO JITAccessGrant (username, permission_name, justification, granted_by,
                                            granted_at, expires_at, revoked)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (username, permission_name, justification, granted_by, now.isoformat(),
             (now + timedelta(minutes=ttl_minutes)).isoformat()),
        )
        return cur.lastrowid

    def has_active_jit_grant(self, username: str, permission_name: str) -> bool:
        row = self.db.execute(
            """SELECT 1 FROM JITAccessGrant WHERE username = ? AND permission_name = ?
               AND revoked = 0 AND expires_at > ? LIMIT 1""",
            (username, permission_name, now_azt().isoformat()),
        ).fetchone()
        return row is not None

    def revoke_jit_grant(self, grant_id: int) -> None:
        self.db.execute(
            "UPDATE JITAccessGrant SET revoked = 1, revoked_at = ? WHERE id = ?",
            (now_azt().isoformat(), grant_id),
        )

    def list_active_grants(self, username: str) -> List[tuple]:
        return self.db.execute(
            "SELECT * FROM JITAccessGrant WHERE username = ? AND revoked = 0 AND expires_at > ?",
            (username, now_azt().isoformat()),
        ).fetchall()

    # --- Break-Glass ---
    def activate_break_glass(self, username: str, reason: str, ttl_minutes: int) -> int:
        from datetime import timedelta
        now = now_azt()
        cur = self.db.execute(
            """INSERT INTO BreakGlassAccessLog (username, reason, activated_at, expires_at)
               VALUES (?, ?, ?, ?)""",
            (username, reason, now.isoformat(), (now + timedelta(minutes=ttl_minutes)).isoformat()),
        )
        return cur.lastrowid

    def is_break_glass_active(self, username: str) -> bool:
        row = self.db.execute(
            """SELECT 1 FROM BreakGlassAccessLog WHERE username = ? AND deactivated_at IS NULL
               AND expires_at > ? LIMIT 1""",
            (username, now_azt().isoformat()),
        ).fetchone()
        return row is not None

    def deactivate_break_glass(self, log_id: int) -> None:
        self.db.execute(
            "UPDATE BreakGlassAccessLog SET deactivated_at = ? WHERE id = ?",
            (now_azt().isoformat(), log_id),
        )

    def record_break_glass_review(self, log_id: int, reviewed_by: str, notes: str) -> None:
        self.db.execute(
            "UPDATE BreakGlassAccessLog SET reviewed_by = ?, reviewed_at = ?, review_notes = ? WHERE id = ?",
            (reviewed_by, now_azt().isoformat(), notes, log_id),
        )

    def list_unreviewed_break_glass(self) -> List[tuple]:
        return self.db.execute(
            "SELECT * FROM BreakGlassAccessLog WHERE reviewed_by IS NULL ORDER BY activated_at"
        ).fetchall()

    # --- Access Certification ---
    def start_campaign(self, title: str, started_by: str) -> int:
        cur = self.db.execute(
            "INSERT INTO AccessCertificationCampaign (title, started_by, started_at, status) "
            "VALUES (?, ?, ?, 'OPEN')",
            (title, started_by, now_azt().isoformat()),
        )
        return cur.lastrowid

    def add_certification_item(self, campaign_id: int, username: str, role_name: str) -> int:
        cur = self.db.execute(
            "INSERT INTO AccessCertificationItem (campaign_id, username, role_name, decision) "
            "VALUES (?, ?, ?, 'PENDING')",
            (campaign_id, username, role_name),
        )
        return cur.lastrowid

    def decide_certification_item(self, item_id: int, decision: str, decided_by: str) -> None:
        self.db.execute(
            "UPDATE AccessCertificationItem SET decision = ?, decided_by = ?, decided_at = ? WHERE id = ?",
            (decision, decided_by, now_azt().isoformat(), item_id),
        )

    def list_campaign_items(self, campaign_id: int) -> List[tuple]:
        return self.db.execute(
            "SELECT * FROM AccessCertificationItem WHERE campaign_id = ?", (campaign_id,)
        ).fetchall()

    def close_campaign(self, campaign_id: int) -> None:
        self.db.execute(
            "UPDATE AccessCertificationCampaign SET status = 'CLOSED', closed_at = ? WHERE id = ?",
            (now_azt().isoformat(), campaign_id),
        )

    # --- PAM Session ---
    def start_pam_session(self, username: str, reason: str) -> int:
        cur = self.db.execute(
            "INSERT INTO PAMSession (username, started_at, reason, commands_log) VALUES (?, ?, ?, '[]')",
            (username, now_azt().isoformat(), reason),
        )
        return cur.lastrowid

    def log_pam_command(self, session_id: int, command: str) -> None:
        row = self.db.execute("SELECT commands_log FROM PAMSession WHERE id = ?", (session_id,)).fetchone()
        commands = json.loads(row["commands_log"]) if row and row["commands_log"] else []
        commands.append({"command": command, "at": now_azt().isoformat()})
        self.db.execute("UPDATE PAMSession SET commands_log = ? WHERE id = ?",
                         (json.dumps(commands), session_id))

    def end_pam_session(self, session_id: int) -> None:
        self.db.execute("UPDATE PAMSession SET ended_at = ? WHERE id = ?",
                         (now_azt().isoformat(), session_id))
