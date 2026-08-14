"""
app/repositories/admin_repository.py — Admin / LoginHistory / PasswordHistory
/ Session. (These are tightly coupled within the admin-identity domain, so
they are kept in one repository — see the same rationale in
`road_repository.py`.)
"""
from typing import List, Optional

from ..core.db_protocol import RowLike
from ..models.entities import AdminEntity, SessionEntity
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class AdminRepository(BaseRepository):
    # --- Admin ---
    def exists(self, username: str) -> bool:
        return self.db.execute("SELECT 1 FROM Admin WHERE username = ?", (username,)).fetchone() is not None

    def count(self) -> int:
        """Phase 2B (bootstrap-aware authorization): used so that
        `AuthenticationService.create_admin` can precisely determine the
        TRUE first-time (bootstrap) state — no admin exists YET."""
        row = self.db.execute("SELECT COUNT(*) AS c FROM Admin").fetchone()
        return row["c"]

    def create(self, username: str, password_hash: str, salt: str, role: Optional[str],
               password_expires_at: str, hash_iterations: int) -> None:
        now_iso = now_azt().isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """INSERT INTO Admin
                   (username, password_hash, salt, created_at, primary_role_name, active,
                    last_login, password_changed_at, failed_attempts, lock_until,
                    mfa_secret, mfa_enabled, password_expires_at, session_count, hash_iterations)
                   VALUES (?, ?, ?, ?, ?, 1, NULL, ?, 0, NULL, NULL, 0, ?, 0, ?)""",
                (username, password_hash, salt, now_iso, role, now_iso, password_expires_at, hash_iterations),
            )
            if role:
                # See the same explanation in repositories/role_repository.py
                # (INSERT OR IGNORE -> portable ON CONFLICT DO NOTHING).
                conn.execute(
                    "INSERT INTO UserRole (username, role_name, assigned_at) VALUES (?, ?, ?) "
                    "ON CONFLICT (username, role_name) DO NOTHING",
                    (username, role, now_iso),
                )

    def get_by_username(self, username: str) -> Optional[AdminEntity]:
        row = self.db.execute("SELECT * FROM Admin WHERE username = ?", (username,)).fetchone()
        return AdminEntity.from_row(row)

    def record_failed_attempt(self, username: str, new_attempts: int, lock_until: Optional[str]) -> None:
        self.db.execute(
            "UPDATE Admin SET failed_attempts = ?, lock_until = ? WHERE username = ?",
            (new_attempts, lock_until, username),
        )

    def record_successful_login(self, username: str) -> None:
        self.db.execute(
            """UPDATE Admin SET failed_attempts = 0, lock_until = NULL, last_login = ?,
                                 session_count = session_count + 1 WHERE username = ?""",
            (now_azt().isoformat(), username),
        )

    def update_password(self, username: str, password_hash: str, salt: str,
                         password_expires_at: str, hash_iterations: int) -> None:
        self.db.execute(
            """UPDATE Admin SET password_hash = ?, salt = ?, password_changed_at = ?,
                                 password_expires_at = ?, hash_iterations = ? WHERE username = ?""",
            (password_hash, salt, now_azt().isoformat(), password_expires_at, hash_iterations, username),
        )

    def rehash_password(self, username: str, password_hash: str, salt: str, hash_iterations: int) -> None:
        """Phase 2F: for 'lazy rehash-on-login' — unlike `update_password`,
        this DOES NOT touch `password_changed_at`/`password_expires_at`,
        because the PASSWORD DOES NOT CHANGE; only the hash of the SAME
        password is RECOMPUTED with a stronger work factor. The user should
        notice nothing."""
        self.db.execute(
            "UPDATE Admin SET password_hash = ?, salt = ?, hash_iterations = ? WHERE username = ?",
            (password_hash, salt, hash_iterations, username),
        )

    def set_mfa_secret(self, username: str, secret: str, enabled: bool) -> None:
        self.db.execute(
            "UPDATE Admin SET mfa_secret = ?, mfa_enabled = ? WHERE username = ?",
            (secret, int(enabled), username),
        )

    def set_active(self, username: str, active: bool) -> None:
        self.db.execute("UPDATE Admin SET active = ? WHERE username = ?", (int(active), username))

    # --- LoginHistory ---
    def log_login_attempt(self, username: str, success: bool, ip: Optional[str],
                           browser: Optional[str], device: Optional[str]) -> None:
        self.db.execute(
            """INSERT INTO LoginHistory (username, ip, browser, device, success, attempted_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (username, ip, browser, device, int(success), now_azt().isoformat()),
        )

    def is_new_device(self, username: str, ip: Optional[str], device: Optional[str]) -> bool:
        """§5 'Device Tracking: new device/new IP' — simple implementation:
        has there been a previous SUCCESSFUL login with this ip/device
        combination?

        PostgreSQL integration validation pass: SQLite's `col IS ?`
        (a NULL-safe comparison against any VALUE, unlike standard SQL)
        was USED here because `ip`/`device` CAN BE `NULL` — in PostgreSQL,
        `IS` ONLY works with `NULL`/`TRUE`/`FALSE`/`DISTINCT FROM`, not with
        a free parameter (discovered via a `syntax error at or near
        'testclient'` when tested against real Postgres). The standard SQL
        `IS NOT DISTINCT FROM` operator would give the same NULL-safe
        result on both backends, but SQLite only understands it from
        3.39.0 (2022-06-22) onward — older SQLite versions (e.g. the one
        bundled with the python.org / actions-python Python 3.9 builds)
        raise `OperationalError: near "DISTINCT": syntax error`. The
        `(col = ? OR (col IS NULL AND ? IS NULL))` form below is the
        portable equivalent: works on every SQLite version and on
        PostgreSQL, at the cost of passing each parameter twice."""
        row = self.db.execute(
            """SELECT 1 FROM LoginHistory WHERE username = ? AND success = 1
               AND (ip = ? OR (ip IS NULL AND ? IS NULL))
               AND (device = ? OR (device IS NULL AND ? IS NULL)) LIMIT 1""",
            (username, ip, ip, device, device),
        ).fetchone()
        return row is None

    def purge_login_history_before(self, threshold_iso: str) -> int:
        cur = self.db.execute("DELETE FROM LoginHistory WHERE attempted_at < ?", (threshold_iso,))
        return cur.rowcount

    # --- PasswordHistory ---
    def add_password_history(self, username: str, password_hash: str, salt: str, hash_iterations: int) -> None:
        self.db.execute(
            "INSERT INTO PasswordHistory (username, password_hash, salt, changed_at, hash_iterations) "
            "VALUES (?, ?, ?, ?, ?)",
            (username, password_hash, salt, now_azt().isoformat(), hash_iterations),
        )

    def recent_password_hashes(self, username: str, limit: int) -> List[tuple]:
        return self.db.execute(
            """SELECT password_hash, salt, hash_iterations FROM PasswordHistory WHERE username = ?
               ORDER BY changed_at DESC LIMIT ?""",
            (username, limit),
        ).fetchall()

    # --- Session ---
    def create_session(self, session: SessionEntity) -> None:
        now_iso = now_azt().isoformat()
        self.db.execute(
            """INSERT INTO Session
               (session_id, username, token_hash, refresh_token_hash, ip, browser, device,
                created_at, expires_at, refresh_expires_at, revoked, revoked_at,
                last_activity_at, device_fingerprint)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)""",
            (session.session_id, session.username, session.token_hash, session.refresh_token_hash,
             session.ip, session.browser, session.device, session.created_at, session.expires_at,
             session.refresh_expires_at, now_iso, session.device_fingerprint),
        )

    def get_session(self, session_id: str) -> Optional[SessionEntity]:
        row = self.db.execute("SELECT * FROM Session WHERE session_id = ?", (session_id,)).fetchone()
        return SessionEntity.from_row(row)

    def get_session_by_refresh_hash(self, refresh_token_hash: str) -> Optional[SessionEntity]:
        row = self.db.execute(
            "SELECT * FROM Session WHERE refresh_token_hash = ? AND revoked = 0", (refresh_token_hash,)
        ).fetchone()
        return SessionEntity.from_row(row)

    def get_session_by_refresh_hash_including_revoked(self, refresh_token_hash: str) -> Optional[SessionEntity]:
        """Production-hardening pass (Phase 7 — refresh token reuse
        detection): with its `revoked = 0` filter, `get_session_by_refresh_hash()`
        CANNOT DISTINGUISH a REUSED (already rotated and revoked) refresh
        token from one that "never existed" — both return `None`. This
        method finds EVERY STATE (revoked INCLUDED) so that
        `AuthenticationService.refresh()` can detect REUSE (a theft
        signal)."""
        row = self.db.execute(
            "SELECT * FROM Session WHERE refresh_token_hash = ?", (refresh_token_hash,)
        ).fetchone()
        return SessionEntity.from_row(row)

    def revoke_session(self, session_id: str) -> None:
        self.db.execute(
            "UPDATE Session SET revoked = 1, revoked_at = ? WHERE session_id = ?",
            (now_azt().isoformat(), session_id),
        )

    def revoke_all_sessions_for_user(self, username: str) -> None:
        self.db.execute(
            "UPDATE Session SET revoked = 1, revoked_at = ? WHERE username = ? AND revoked = 0",
            (now_azt().isoformat(), username),
        )

    def touch_session_activity(self, session_id: str) -> None:
        """§3: updates the 'last activity' timestamp for idle-timeout
        purposes — runs on EVERY successful call to `verify_session()`."""
        self.db.execute(
            "UPDATE Session SET last_activity_at = ? WHERE session_id = ?",
            (now_azt().isoformat(), session_id),
        )

    def list_active_sessions(self, username: str) -> List[SessionEntity]:
        rows = self.db.execute(
            "SELECT * FROM Session WHERE username = ? AND revoked = 0 ORDER BY created_at ASC",
            (username,),
        ).fetchall()
        return [SessionEntity.from_row(r) for r in rows]

    def count_active_sessions(self, username: str) -> int:
        row = self.db.execute(
            "SELECT COUNT(*) AS c FROM Session WHERE username = ? AND revoked = 0", (username,)
        ).fetchone()
        return row["c"]

    def get_oldest_active_session_id(self, username: str) -> Optional[str]:
        row = self.db.execute(
            "SELECT session_id FROM Session WHERE username = ? AND revoked = 0 "
            "ORDER BY created_at ASC LIMIT 1",
            (username,),
        ).fetchone()
        return row["session_id"] if row else None

    # --- OtpChallenge (§1: SMS/Email OTP) ---
    def create_otp_challenge(self, username: str, channel: str, code_hash: str, ttl_minutes: int) -> int:
        from datetime import timedelta
        now = now_azt()
        cur = self.db.execute(
            """INSERT INTO OtpChallenge (username, channel, code_hash, created_at, expires_at,
                                          consumed, attempts)
               VALUES (?, ?, ?, ?, ?, 0, 0)""",
            (username, channel, code_hash, now.isoformat(), (now + timedelta(minutes=ttl_minutes)).isoformat()),
        )
        return cur.lastrowid

    def get_active_otp_challenge(self, username: str, channel: str) -> Optional[RowLike]:
        return self.db.execute(
            """SELECT id, code_hash, expires_at, attempts FROM OtpChallenge
               WHERE username = ? AND channel = ? AND consumed = 0
               ORDER BY id DESC LIMIT 1""",
            (username, channel),
        ).fetchone()

    def increment_otp_attempts(self, otp_id: int) -> None:
        self.db.execute("UPDATE OtpChallenge SET attempts = attempts + 1 WHERE id = ?", (otp_id,))

    def mark_otp_consumed(self, otp_id: int) -> None:
        self.db.execute("UPDATE OtpChallenge SET consumed = 1 WHERE id = ?", (otp_id,))
