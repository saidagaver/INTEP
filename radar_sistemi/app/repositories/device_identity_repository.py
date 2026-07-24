"""app/repositories/device_identity_repository.py — v5.2: DeviceCertificate
+ APIClient (VOLUME I §6.7, VOLUME II §10-11)."""
from typing import List, Optional

from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class DeviceIdentityRepository(BaseRepository):
    # --- DeviceCertificate ---
    def issue_certificate(self, device_type: str, device_code: str, certificate_serial: str,
                           public_key_fingerprint: str, validity_days: int) -> int:
        from datetime import timedelta
        now = now_azt()
        cur = self.db.execute(
            """INSERT INTO DeviceCertificate
               (device_type, device_code, certificate_serial, public_key_fingerprint,
                issued_at, expires_at, revoked)
               VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (device_type, device_code, certificate_serial, public_key_fingerprint,
             now.isoformat(), (now + timedelta(days=validity_days)).isoformat()),
        )
        return cur.lastrowid

    def get_active_certificate(self, device_type: str, device_code: str):
        return self.db.execute(
            """SELECT * FROM DeviceCertificate WHERE device_type = ? AND device_code = ?
               AND revoked = 0 ORDER BY issued_at DESC LIMIT 1""",
            (device_type, device_code),
        ).fetchone()

    def revoke_certificate(self, certificate_serial: str, reason: str) -> None:
        self.db.execute(
            "UPDATE DeviceCertificate SET revoked = 1, revoked_at = ?, revoke_reason = ? "
            "WHERE certificate_serial = ?",
            (now_azt().isoformat(), reason, certificate_serial),
        )

    def list_expiring_soon(self, within_days: int) -> List[tuple]:
        from datetime import timedelta
        threshold = (now_azt() + timedelta(days=within_days)).isoformat()
        return self.db.execute(
            "SELECT * FROM DeviceCertificate WHERE revoked = 0 AND expires_at <= ? ORDER BY expires_at",
            (threshold,),
        ).fetchall()

    # --- APIClient ---
    def register_client(self, client_id: str, client_name: str, secret_hash: str, scopes: List[str],
                         created_by: Optional[str] = None, rate_limit_per_minute: int = 60) -> None:
        self.db.execute(
            """INSERT INTO APIClient (client_id, client_name, secret_hash, scopes,
                                       rate_limit_per_minute, active, created_at, created_by)
               VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
            (client_id, client_name, secret_hash, ",".join(scopes), rate_limit_per_minute,
             now_azt().isoformat(), created_by),
        )

    def get_client(self, client_id: str) -> Optional[tuple]:
        return self.db.execute("SELECT * FROM APIClient WHERE client_id = ?", (client_id,)).fetchone()

    def touch_last_used(self, client_id: str) -> None:
        self.db.execute("UPDATE APIClient SET last_used_at = ? WHERE client_id = ?",
                         (now_azt().isoformat(), client_id))

    def deactivate_client(self, client_id: str) -> None:
        self.db.execute("UPDATE APIClient SET active = 0 WHERE client_id = ?", (client_id,))
