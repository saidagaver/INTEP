"""
app/services/authentication_service.py — security-hardened auth service.

Capabilities:
  - **Password policy**: minimum 12 characters (default), + a check that
    it CANNOT BE THE SAME as the username (see `security/password_policy.py`).
  - **Login Lockout**: 30 minutes by default — per the spec.
  - **IP-based Brute-Force protection**: `RateLimiter` — if there are too
    many attempts from one IP (with any username) in a short period,
    `RateLimitExceededException` is raised. This covers the "many attempts
    against different accounts from one IP" scenario that PER-ACCOUNT
    lockout CANNOT CATCH.
  - **CAPTCHA groundwork**: `requires_captcha(ip)` — signals that the UI
    should show a CAPTCHA after the Nth attempt (does NOT perform the
    verification itself).
  - **Admin notification**: when an account is locked, `NotificationService`
    (if provided) sends an alert to the security channel.
  - **Session hardening**: device fingerprint (`device_fingerprint`), a
    concurrent-session limit (if exceeded, the OLDEST session is
    automatically revoked), idle timeout, and admin-initiated revocation
    of any session (`revoke_session_as_admin`, protected by RBAC).
  - **SMS/Email OTP**: `send_otp_challenge()`/`verify_otp_challenge()` —
    UNLIKE TOTP, these are server-side stored (HASH only), one-time,
    time-limited codes (see the `OtpChallenge` table).

Password hashing, password history, TOTP MFA, access/refresh tokens, and
audit integration are also part of this service's baseline behavior.
"""
from datetime import datetime, timedelta
from typing import NamedTuple, Optional

from ..config import get_settings
from ..core.context import set_actor
from ..core.events import EventBus
from ..core.metrics import auth_failed_logins_total, auth_rate_limit_blocks_total
from ..events.event_names import ADMIN_LOGGED_IN
from ..exceptions import (
    AccountInactiveException,
    AccountLockedException,
    InvalidCredentialsException,
    InvalidMFACodeException,
    InvalidSessionException,
    MFARequiredException,
    PasswordExpiredException,
    PasswordReuseException,
    PermissionDeniedException,
    RateLimitExceededException,
)
from ..repositories.admin_repository import AdminRepository
from ..security.hashing import DEFAULT_ITERATIONS, hash_password, new_salt, verify_password
from ..security.mfa import generate_numeric_otp, generate_totp_secret, get_provisioning_uri, verify_totp
from ..security.password_policy import validate_password_strength
from ..security.rate_limiter import RateLimiter, should_require_captcha
from ..security.rbac import require_permission
from ..security.tokens import create_access_token, create_refresh_token, hash_token, verify_access_token
from ..utils.datetime_utils import now_azt
from ..utils.id_utils import new_session_id
from .audit_service import AuditLogType, AuditService
from .authorization_service import AuthorizationService
from .notification_service import NotificationService


class LoginResult(NamedTuple):
    username: str
    session_id: str
    access_token: str
    refresh_token: str


class AuthenticationService:
    def __init__(self, admin_repository: AdminRepository, audit_service: AuditService,
                 event_bus: Optional[EventBus] = None,
                 authorization_service: Optional[AuthorizationService] = None,
                 notification_service: Optional[NotificationService] = None,
                 login_rate_limiter: Optional[RateLimiter] = None):
        self.admin_repository = admin_repository
        self.audit_service = audit_service
        self.event_bus = event_bus
        self.authorization_service = authorization_service
        self.notification_service = notification_service
        settings = get_settings()
        self.login_rate_limiter = login_rate_limiter or RateLimiter(
            max_events=settings.login_rate_limit_per_ip,
            window_seconds=settings.login_rate_limit_window_minutes * 60,
        )

    def _require_authorization_service(self) -> AuthorizationService:
        """`authorization_service` is `Optional` at construction (some
        composition roots — e.g. minimal test containers — legitimately
        omit it), but every self-service method below (`change_password`/
        `enable_mfa`/`disable_mfa`/post-bootstrap `create_admin`) that
        reaches this point needs a REAL permission check, not a crash on
        `None.check_permission(...)`. This mirrors `security/rbac.py:
        require_permission()`'s own `authorization_service is None` guard
        for the exact same reason: fail with a clear, actionable error
        instead of an opaque `AttributeError`."""
        if self.authorization_service is None:
            raise RuntimeError(
                f"{self.__class__.__name__}.authorization_service verilməyib — "
                f"bu əməliyyat icazə yoxlaması tələb edir"
            )
        return self.authorization_service

    # --- Account creation ---
    def create_admin(self, actor_username: Optional[str], username: str, password: str,
                      role: Optional[str] = None) -> None:
        """Bootstrap-aware permission: the SAME
        `(actor_username, username, ...)` signature model used in
        `assign_role`.

        BOOTSTRAP (ONLY for the ACTUAL first time): if NO admin account
        exists in the system yet (`admin_repository.count() == 0`),
        creation with `actor_username=None` is ALLOWED — because before
        this moment there is NO ONE who COULD hold the `CAN_MANAGE_USERS`
        permission. This is valid ONLY under this condition: once a
        single admin has been created, this path is NO LONGER reachable
        (the `else` branch below is mandatory) —
        `tests/security/test_authorization_coverage.py` has a dedicated
        test verifying this is EXACTLY bootstrap-only.

        AFTER BOOTSTRAP: `actor_username` is REQUIRED and must hold the
        `CAN_MANAGE_USERS` permission — the SAME requirement as
        `assign_role`, because creating an account and assigning a role
        are at the SAME danger level (it is possible to assign ANY role,
        including SuperAdmin)."""
        if self.admin_repository.exists(username):
            raise InvalidCredentialsException()  # generic — existence is not leaked

        is_bootstrap = self.admin_repository.count() == 0
        if not is_bootstrap:
            if not actor_username:
                raise PermissionDeniedException("(anonim — bootstrap artıq bağlıdır)", "CAN_MANAGE_USERS")
            self._require_authorization_service().check_permission(actor_username, "CAN_MANAGE_USERS")

        validate_password_strength(password, username=username)
        settings = get_settings()
        salt = new_salt()
        pw_hash = hash_password(password, salt).hex()  # DEFAULT_ITERATIONS is used
        expires_at = (now_azt() + timedelta(days=settings.password_expiry_days)).isoformat()
        self.admin_repository.create(username, pw_hash, salt.hex(), role, expires_at, DEFAULT_ITERATIONS)
        self.admin_repository.add_password_history(username, pw_hash, salt.hex(), DEFAULT_ITERATIONS)
        self.audit_service.log(
            actor_username or username, "admin_created",
            f"target={username} role={role} bootstrap={is_bootstrap}",
        )

    # --- Brute-force / CAPTCHA groundwork ---
    def requires_captcha(self, ip: Optional[str]) -> bool:
        if not ip:
            return False
        settings = get_settings()
        return should_require_captcha(self.login_rate_limiter.count(ip), settings.captcha_after_attempts)

    # --- Login ---
    def login(self, username: str, password: str, ip: Optional[str] = None,
              browser: Optional[str] = None, device: Optional[str] = None,
              device_fingerprint: Optional[str] = None, mfa_code: Optional[str] = None) -> LoginResult:
        settings = get_settings()

        # §4 Brute Force Protection: an IP-based limit — with any
        # username, based ONLY on the sending IP. Applied INDEPENDENTLY
        # of per-account lockout.
        if ip:
            if not self.login_rate_limiter.is_allowed(ip):
                self.audit_service.log("system", f"{AuditLogType.SECURITY}.rate_limit_blocked",
                                        f"ip={ip} bloklandı (login rate limit)", success=False)
                auth_rate_limit_blocks_total.labels(scope="login_ip").inc()
                raise RateLimitExceededException(
                    f"{settings.login_rate_limit_window_minutes} dəqiqə sonra yenidən cəhd edin"
                )
            self.login_rate_limiter.record(ip)

        admin = self.admin_repository.get_by_username(username)

        if admin is None:
            self.admin_repository.log_login_attempt(username, False, ip, browser, device)
            auth_failed_logins_total.inc()
            raise InvalidCredentialsException()

        if not admin.active:
            self.admin_repository.log_login_attempt(username, False, ip, browser, device)
            raise AccountInactiveException()

        now_iso = now_azt().isoformat()
        if admin.lock_until and admin.lock_until > now_iso:
            self.admin_repository.log_login_attempt(username, False, ip, browser, device)
            raise AccountLockedException(admin.lock_until)

        if not verify_password(password, admin.salt, admin.password_hash, admin.hash_iterations):
            new_attempts = admin.failed_attempts + 1
            lock_until = None
            if new_attempts >= settings.max_login_attempt:
                lock_until = (now_azt() + timedelta(minutes=settings.lockout_minutes)).isoformat()
            self.admin_repository.record_failed_attempt(username, new_attempts, lock_until)
            self.admin_repository.log_login_attempt(username, False, ip, browser, device)
            auth_failed_logins_total.inc()
            if lock_until:
                self.audit_service.log(username, f"{AuditLogType.SECURITY}.account_locked",
                                        f"{new_attempts} uğursuz cəhddən sonra {lock_until}-dək bloklandı",
                                        success=False)
                self._notify_admin_of_lockout(username, lock_until)
            raise InvalidCredentialsException()

        if admin.hash_iterations < DEFAULT_ITERATIONS:
            # "lazy rehash-on-login" — the password has ALREADY
            # been VERIFIED (above); we now SILENTLY re-hash the SAME
            # password with a NEW, stronger work factor. The user notices
            # nothing, there is NO forced reset, and
            # `password_changed_at`/`password_expires_at` are NOT TOUCHED
            # (the password does NOT change, only its storage form is
            # strengthened).
            new_salt_bytes = new_salt()
            new_hash = hash_password(password, new_salt_bytes, DEFAULT_ITERATIONS).hex()
            self.admin_repository.rehash_password(username, new_hash, new_salt_bytes.hex(), DEFAULT_ITERATIONS)
            self.audit_service.log(
                username, f"{AuditLogType.SECURITY}.password_hash_upgraded",
                f"{admin.hash_iterations} -> {DEFAULT_ITERATIONS} təkrar (lazy rehash-on-login)",
            )

        if admin.password_expires_at and admin.password_expires_at < now_iso:
            self.admin_repository.log_login_attempt(username, False, ip, browser, device)
            raise PasswordExpiredException()

        if admin.mfa_enabled:
            if not mfa_code:
                raise MFARequiredException()
            # `enable_mfa()` ALWAYS sets `mfa_secret` TOGETHER WITH
            # `mfa_enabled=True` (see below) — whenever this flag is
            # true, the secret is ALWAYS populated.
            assert admin.mfa_secret is not None
            if not verify_totp(admin.mfa_secret, mfa_code):
                self.admin_repository.log_login_attempt(username, False, ip, browser, device)
                raise InvalidMFACodeException()

        is_new_device = self.admin_repository.is_new_device(username, ip, device)

        self.admin_repository.record_successful_login(username)
        self.admin_repository.log_login_attempt(username, True, ip, browser, device)
        if ip:
            self.login_rate_limiter.reset(ip)  # successful login — this IP's counter is reset

        # §3 Concurrent Session Control: if over the limit, the OLDEST
        # session(s) are automatically revoked so the new login has room.
        while self.admin_repository.count_active_sessions(username) >= settings.max_concurrent_sessions:
            oldest = self.admin_repository.get_oldest_active_session_id(username)
            if not oldest:
                break
            self.admin_repository.revoke_session(oldest)
            self.audit_service.log(username, f"{AuditLogType.SECURITY}.session_limit_evicted",
                                    f"session_id={oldest} (eyni-zamanlı sessiya limiti)")

        session_id = new_session_id()
        access_token = create_access_token(session_id, username)
        refresh_token = create_refresh_token()
        expires_at = (now_azt() + timedelta(minutes=settings.session_ttl_minutes)).isoformat()
        refresh_expires_at = (now_azt() + timedelta(days=settings.refresh_token_ttl_days)).isoformat()

        from ..models.entities import SessionEntity
        self.admin_repository.create_session(SessionEntity(
            session_id=session_id, username=username, token_hash=hash_token(access_token),
            refresh_token_hash=hash_token(refresh_token), ip=ip, browser=browser, device=device,
            created_at=now_azt().isoformat(), expires_at=expires_at,
            refresh_expires_at=refresh_expires_at, device_fingerprint=device_fingerprint,
        ))

        set_actor(username)
        self.audit_service.log(username, f"{AuditLogType.LOGIN}.success", "giriş uğurlu")
        if is_new_device:
            self.audit_service.log(username, f"{AuditLogType.SECURITY}.new_device",
                                    f"yeni cihaz/IP-dən giriş: ip={ip} device={device}")
        if self.event_bus:
            self.event_bus.publish(ADMIN_LOGGED_IN, {"username": username, "ip": ip, "new_device": is_new_device})

        return LoginResult(username=username, session_id=session_id,
                            access_token=access_token, refresh_token=refresh_token)

    def _notify_admin_of_lockout(self, username: str, lock_until: str) -> None:
        if not self.notification_service:
            return
        try:
            self.notification_service.send_with_retry(
                "EMAIL", "security@az-radar.gov.az",
                f"Hesab bloklandı: {username} ({lock_until}-dək)",
                subject="Təhlükəsizlik xəbərdarlığı — hesab bloklandı",
            )
        except Exception:
            pass  # a notification failure must NOT BREAK the authentication flow

    def _notify_admin_of_refresh_token_reuse(self, username: str) -> None:
        """Production-hardening pass (Phase 7): REUSE of a refresh token
        that has already been rotated away — this can be a genuine
        indicator of theft (see `refresh()`)."""
        if not self.notification_service:
            return
        try:
            self.notification_service.send_with_retry(
                "EMAIL", "security@az-radar.gov.az",
                f"'{username}' üçün rotasiya olunmuş refresh token TƏKRAR istifadə edildi "
                f"— bütün sessiyalar ehtiyat tədbiri kimi ləğv edildi. Mümkün token oğurluğu.",
                subject="Təhlükəsizlik xəbərdarlığı — refresh token reuse aşkarlandı",
            )
        except Exception:
            pass  # a notification failure must NOT BREAK the authentication flow

    def logout(self, session_id: str) -> None:
        session = self.admin_repository.get_session(session_id)
        self.admin_repository.revoke_session(session_id)
        if session:
            self.audit_service.log(session.username, AuditLogType.LOGOUT, f"session_id={session_id}")

    def refresh(self, refresh_token: str) -> LoginResult:
        token_hash = hash_token(refresh_token)
        session = self.admin_repository.get_session_by_refresh_hash(token_hash)
        if session is None:
            # Production-hardening pass (Phase 7 — refresh token reuse
            # detection, industry-standard practice for rotating refresh
            # tokens): "not found" is AMBIGUOUS — either this token never
            # existed, OR it is a PREVIOUSLY-VALID token that was already
            # rotated away (i.e. someone is replaying a stolen/old token).
            # The latter is a genuine theft signal: revoke EVERY session
            # for that user immediately, don't just silently 401.
            reused = self.admin_repository.get_session_by_refresh_hash_including_revoked(token_hash)
            if reused is not None and reused.revoked:
                self.admin_repository.revoke_all_sessions_for_user(reused.username)
                self.audit_service.log(
                    reused.username, f"{AuditLogType.SECURITY}.refresh_token_reuse_detected",
                    f"session_id={reused.session_id} — BÜTÜN aktiv sessiyalar ehtiyat tədbiri "
                    f"kimi ləğv edildi (artıq rotasiya olunmuş refresh token TƏKRAR istifadə edildi)",
                    success=False,
                )
                self._notify_admin_of_refresh_token_reuse(reused.username)
            raise InvalidSessionException("refresh token tapılmadı və ya ləğv edilib")
        now_iso = now_azt().isoformat()
        if session.refresh_expires_at and session.refresh_expires_at < now_iso:
            raise InvalidSessionException("refresh token vaxtı bitib")

        settings = get_settings()
        # Found via this implementation's OWN
        # API-boundary test: PREVIOUSLY `create_access_token()` used the
        # OLD `session.session_id` (revoked one line below) INSTEAD OF
        # the not-yet-created `new_session_id_` — as a result, the access
        # token returned by `refresh()`, when `verify_session()` was
        # called, pointed to a session that no longer EXISTED/was
        # REVOKED, and ALWAYS failed with `InvalidSessionException`. The
        # existing test (`test_refresh_token_issues_new_access_token`)
        # did not catch this, because it ONLY checked that the token was
        # DIFFERENT from the old one, NOT that it was ACTUALLY working.
        new_session_id_ = new_session_id()
        new_access = create_access_token(new_session_id_, session.username)
        self.admin_repository.revoke_session(session.session_id)
        expires_at = (now_azt() + timedelta(minutes=settings.session_ttl_minutes)).isoformat()
        from ..models.entities import SessionEntity
        new_refresh = create_refresh_token()
        refresh_expires_at = (now_azt() + timedelta(days=settings.refresh_token_ttl_days)).isoformat()
        self.admin_repository.create_session(SessionEntity(
            session_id=new_session_id_, username=session.username, token_hash=hash_token(new_access),
            refresh_token_hash=hash_token(new_refresh), ip=session.ip, browser=session.browser,
            device=session.device, created_at=now_azt().isoformat(), expires_at=expires_at,
            refresh_expires_at=refresh_expires_at, device_fingerprint=session.device_fingerprint,
        ))
        return LoginResult(username=session.username, session_id=new_session_id_,
                            access_token=new_access, refresh_token=new_refresh)

    def verify_session(self, access_token: str):
        """Returns `session_id`/`username`. REJECTED if the session has
        been revoked or has exceeded the idle threshold; otherwise the
        "last activity" timestamp is UPDATED (sliding idle-timeout)."""
        payload = verify_access_token(access_token)  # signature/expiry check
        session = self.admin_repository.get_session(payload.session_id)
        if session is None or session.revoked:
            raise InvalidSessionException("sessiya ləğv edilib")

        settings = get_settings()
        if session.last_activity_at:
            idle_deadline = (
                datetime.fromisoformat(session.last_activity_at)
                + timedelta(minutes=settings.session_idle_timeout_minutes)
            )
            if now_azt() > idle_deadline:
                self.admin_repository.revoke_session(session.session_id)
                self.audit_service.log(session.username, f"{AuditLogType.SECURITY}.session_idle_timeout",
                                        f"session_id={session.session_id}")
                raise InvalidSessionException("sessiya boşdayanma (idle) həddini keçib")

        self.admin_repository.touch_session_activity(session.session_id)
        return payload

    def list_active_sessions(self, username: str):
        return self.admin_repository.list_active_sessions(username)

    @require_permission("CAN_MANAGE_USERS")
    def revoke_session_as_admin(self, actor_username: str, target_session_id: str) -> None:
        """§3: 'Any session can be revoked by an Administrator' —
        protected by RBAC (only an admin holding the `CAN_MANAGE_USERS`
        permission can revoke another user's session)."""
        session = self.admin_repository.get_session(target_session_id)
        self.admin_repository.revoke_session(target_session_id)
        target = session.username if session else "naməlum"
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.admin_revoked_session",
                                f"session_id={target_session_id} (istifadəçi: {target})")

    # --- Password change (Policy + History) ---
    def change_password(self, actor_username: str, username: str, new_password: str) -> None:
        """This method PREVIOUSLY
        performed NO identity/permission check at all — `username` was
        freely chosen by the caller, meaning ANY actor could change ANY
        account's password (without knowing the current password). Now:
        EITHER `actor_username == username` (the account owner is
        changing their own password — the current password is not
        verified via `verify_password` at the DB level here, because this
        is a service-level call; session/password confirmation will be
        done at the HTTP layer), OR the actor must hold the
        `CAN_MANAGE_USERS` permission (an admin-forced reset)."""
        if actor_username != username:
            self._require_authorization_service().check_permission(actor_username, "CAN_MANAGE_USERS")

        validate_password_strength(new_password, username=username)

        settings = get_settings()
        recent = self.admin_repository.recent_password_hashes(username, settings.password_history_size)
        for password_hash, salt, iterations in recent:
            if verify_password(new_password, salt, password_hash, iterations):
                raise PasswordReuseException(settings.password_history_size)

        salt = new_salt()
        pw_hash = hash_password(new_password, salt).hex()  # DEFAULT_ITERATIONS is used
        expires_at = (now_azt() + timedelta(days=settings.password_expiry_days)).isoformat()
        self.admin_repository.update_password(username, pw_hash, salt.hex(), expires_at, DEFAULT_ITERATIONS)
        self.admin_repository.add_password_history(username, pw_hash, salt.hex(), DEFAULT_ITERATIONS)
        self.admin_repository.revoke_all_sessions_for_user(username)  # ALL sessions revoked on password change
        self.audit_service.log(actor_username, "PASSWORD_CHANGED",
                                f"target={username}, parol dəyişdirildi, bütün sessiyalar ləğv edildi")

    # --- MFA (TOTP) ---
    def enable_mfa(self, actor_username: str, username: str) -> str:
        """Generates and stores a TOTP secret, and returns the
        `otpauth://` URI (converting it to a QR code is the frontend's
        job). Previously there was no
        identity/permission check — any actor could REGENERATE the MFA
        secret for any account (with a new secret whose owner they didn't
        know — this was as dangerous as DISABLING MFA, since ONLY the
        caller knows the new secret). Now: the account owner themselves,
        OR `CAN_MANAGE_USERS` is required."""
        if actor_username != username:
            self._require_authorization_service().check_permission(actor_username, "CAN_MANAGE_USERS")
        secret = generate_totp_secret()
        self.admin_repository.set_mfa_secret(username, secret, enabled=True)
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.mfa_enabled", f"target={username}")
        return get_provisioning_uri(secret, username)

    def disable_mfa(self, actor_username: str, username: str) -> None:
        """Previously there was no
        identity/permission check — any actor could disable MFA
        protection on any account (an account-takeover risk). Now: the
        account owner themselves, OR `CAN_MANAGE_USERS` is required."""
        if actor_username != username:
            self._require_authorization_service().check_permission(actor_username, "CAN_MANAGE_USERS")
        self.admin_repository.set_mfa_secret(username, "", enabled=False)
        self.audit_service.log(actor_username, f"{AuditLogType.SECURITY}.mfa_disabled", f"target={username}")

    # --- SMS/Email OTP (§1: alternative MFA channels) ---
    def send_otp_challenge(self, username: str, channel: str, recipient: str) -> None:
        """`channel`: 'SMS' | 'EMAIL'. `recipient` (phone/email) is
        provided by the caller — the Admin profile does not store contact
        information in the current schema (see the README; this is an
        illustrative flow)."""
        settings = get_settings()
        code = generate_numeric_otp(settings.otp_length)
        code_hash = hash_token(code)
        self.admin_repository.create_otp_challenge(username, channel, code_hash, settings.otp_ttl_minutes)
        if self.notification_service:
            self.notification_service.send_with_retry(channel, recipient, f"Təsdiq kodunuz: {code}")
        self.audit_service.log(username, f"{AuditLogType.SECURITY}.otp_sent", f"channel={channel}")

    def verify_otp_challenge(self, username: str, channel: str, code: str) -> bool:
        challenge = self.admin_repository.get_active_otp_challenge(username, channel)
        if not challenge:
            raise InvalidMFACodeException()

        otp_id, code_hash, expires_at, attempts = (
            challenge["id"], challenge["code_hash"], challenge["expires_at"], challenge["attempts"]
        )
        if attempts >= 5 or expires_at < now_azt().isoformat():
            raise InvalidMFACodeException()

        if hash_token(code) != code_hash:
            self.admin_repository.increment_otp_attempts(otp_id)
            raise InvalidMFACodeException()

        self.admin_repository.mark_otp_consumed(otp_id)
        self.audit_service.log(username, f"{AuditLogType.SECURITY}.otp_verified", f"channel={channel}")
        return True
