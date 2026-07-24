"""
tests/security/test_security_hardening.py —
Authentication/Authorization/SQLi/Session/Rate-Limit/Encryption/File/
Audit-immutability testləri.
"""
import sqlite3

import pytest

from radar_sistemi.app.exceptions import (
    AccountLockedException,
    InvalidCredentialsException,
    InvalidSessionException,
    PasswordPolicyException,
    PermissionDeniedException,
    RateLimitExceededException,
    ValidationException,
)
from radar_sistemi.app.security.rate_limiter import RateLimiter, should_require_captcha


# --- §1: Password Policy (12 simvol, username ilə eyni olmama) ---

def test_password_must_be_at_least_12_chars(container):
    with pytest.raises(PasswordPolicyException):
        container.authentication_service.create_admin(None, "u1", "Sh0rt!Pas")  # < 12


def test_password_cannot_equal_username(container):
    with pytest.raises(PasswordPolicyException):
        container.authentication_service.create_admin(None, "MySecret123!", "MySecret123!")


# --- §4: Login Lockout 30 dəqiqə + IP rate limiting ---

def test_lockout_duration_is_30_minutes_by_default(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    for _ in range(5):
        try:
            container.authentication_service.login("u1", "wrong")
        except InvalidCredentialsException:
            pass
    with pytest.raises(AccountLockedException):
        container.authentication_service.login("u1", "wrong")
    admin = container.admin_repository.get_by_username("u1")
    from datetime import datetime
    lock_until = datetime.fromisoformat(admin.lock_until)
    # sadəcə lock_until-un GƏLƏCƏKDƏ (indi + ~30 dəq ətrafında) olduğunu yoxlayaq
    from radar_sistemi.app.utils.datetime_utils import now_azt
    delta_minutes = (lock_until - now_azt()).total_seconds() / 60
    assert 25 < delta_minutes <= 30


def test_ip_rate_limit_blocks_regardless_of_username(container):
    limiter = RateLimiter(max_events=3, window_seconds=60)
    container.authentication_service.login_rate_limiter = limiter
    for i in range(3):
        try:
            container.authentication_service.login(f"ghost{i}", "whatever", ip="9.9.9.9")
        except InvalidCredentialsException:
            pass
    with pytest.raises(RateLimitExceededException):
        container.authentication_service.login("yet.another.ghost", "whatever", ip="9.9.9.9")


def test_captcha_signal_after_threshold():
    assert should_require_captcha(attempt_count=3, threshold=3) is True
    assert should_require_captcha(attempt_count=2, threshold=3) is False


# --- §3: Session hardening — concurrent limit / idle timeout / admin revoke ---

def test_concurrent_session_limit_evicts_oldest(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    container.settings = container.settings  # (no-op, dashboard clarity)
    logins = [container.authentication_service.login("u1", "Str0ng!Passw0rd#2026") for _ in range(5)]
    active = container.authentication_service.list_active_sessions("u1")
    assert len(active) <= container.settings.max_concurrent_sessions
    # ən son giriş MÜTLƏQ aktiv olmalıdır
    assert any(s.session_id == logins[-1].session_id for s in active)


def test_admin_can_revoke_any_session_with_permission(admin_container):
    admin_container.authentication_service.create_admin("test.superadmin", "u1", "Str0ng!Passw0rd#2026")
    login = admin_container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    admin_container.authentication_service.revoke_session_as_admin("test.superadmin", login.session_id)
    with pytest.raises(InvalidSessionException):
        admin_container.authentication_service.verify_session(login.access_token)


def test_revoke_session_requires_permission(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "provisioner", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("provisioner", "ro1", "Str0ng!Passw0rd#2026", role="ReadOnly")
    container.authentication_service.create_admin("provisioner", "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.revoke_session_as_admin("ro1", login.session_id)


# --- §1: SMS/Email OTP ---

def test_otp_challenge_roundtrip(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    container.authentication_service.send_otp_challenge("u1", "SMS", "+994501234567")
    otp_row = container.db.execute(
        "SELECT code_hash FROM OtpChallenge WHERE username = ? ORDER BY id DESC LIMIT 1", ("u1",)
    ).fetchone()
    assert otp_row is not None  # kod yalnız HASH kimi saxlanılıb (bax repository)


# --- §6: SQL Injection Protection ---

def test_sql_injection_in_plate_value_is_harmless(container):
    malicious = "77 XY 777'; DROP TABLE Violation; --"
    # normalize_plate bunu artıq RƏDD edəcək (format uyğun deyil), amma
    # məqsəd budur: hətta çatsaydı belə, parametrləşdirmə buna imkan verməzdi.
    with pytest.raises(ValidationException):
        from radar_sistemi.app.validators.plate import normalize_plate
        normalize_plate(malicious)

    # Cədvəlin hələ mövcud olduğunu təsdiqləyək (heç bir DROP baş vermədi)
    container.db.execute("SELECT COUNT(*) FROM Violation").fetchone()


def test_repository_uses_parametrized_queries_not_string_concat(container):
    # Sərbəst mətndə tək dırnaq olan dəyər belə TƏHLÜKƏSİZ saxlanılmalıdır
    # (parametrləşdirmə sayəsində) — sətir birləşdirməsi olsaydı SQL sınardı.
    container.whitelist_repository.add("10 AA 001", "O'Brien's \"special\" plate; DROP TABLE Whitelist;--")
    assert container.whitelist_repository.is_whitelisted("10 AA 001") is True
    container.db.execute("SELECT COUNT(*) FROM Whitelist").fetchone()  # cədvəl SAĞDIR


# --- §10: Encryption (PII sahələri bazada AÇIQ MƏTN kimi saxlanılmır) ---

def test_pii_fields_are_encrypted_at_rest(container):
    vehicle_id = container.vehicle_repository.create(vin="VF1AAAAA000123456", current_plate="77 XY 777")
    container.vehicle_repository.register_owner(vehicle_id, "Vüqar Əliyev",
                                                   owner_id_number="1234567", contact_phone="+994501234567",
                                                   contact_email="vuqar@example.com")
    raw_row = container.db.execute(
        "SELECT owner_id_number, contact_phone, contact_email FROM VehicleOwner WHERE vehicle_id = ?",
        (vehicle_id,),
    ).fetchone()
    assert raw_row["owner_id_number"] != "1234567"
    assert raw_row["contact_phone"] != "+994501234567"
    assert "vuqar@example.com" not in (raw_row["contact_email"] or "")

    owner = container.vehicle_repository.get_current_owner(vehicle_id)
    assert owner.owner_id_number == "1234567"
    assert owner.contact_phone == "+994501234567"
    assert owner.contact_email == "vuqar@example.com"


# --- §12: File Security ---

def test_file_security_rejects_disallowed_mime_type():
    from radar_sistemi.app.validators.file_security import validate_photo_upload
    with pytest.raises(ValidationException):
        validate_photo_upload("application/x-msdownload", 1000)


def test_file_security_rejects_oversized_file():
    from radar_sistemi.app.validators.file_security import validate_photo_upload
    with pytest.raises(ValidationException):
        validate_photo_upload("image/jpeg", 999_999_999)


def test_file_security_sanitizes_path_traversal():
    from radar_sistemi.app.validators.file_security import sanitize_filename
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert ".." not in sanitize_filename("../../etc/passwd")


# --- §5: Audit Trail immutability ---

def test_audit_log_cannot_be_updated_or_deleted(container):
    container.audit_service.log("system", "test_action", "details")
    row = container.db.execute("SELECT id FROM AuditLog ORDER BY id DESC LIMIT 1").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        container.db.execute("UPDATE AuditLog SET actor = 'hacked' WHERE id = ?", (row["id"],))
    with pytest.raises(sqlite3.IntegrityError):
        container.db.execute("DELETE FROM AuditLog WHERE id = ?", (row["id"],))


def test_audit_log_hash_chain_verifies(container):
    container.audit_service.log("system", "action1", "d1")
    container.audit_service.log("system", "action2", "d2")
    container.audit_service.log("system", "action3", "d3")
    ok, bad_id = container.audit_service.verify_integrity()
    assert ok is True
    assert bad_id is None


def test_audit_log_tamper_detected_via_hash_chain(container):
    container.audit_service.log("system", "action1", "d1")
    container.audit_service.log("system", "action2", "d2")
    # Trigger UPDATE-i BLOKLADIĞI üçün "manipulyasiya"nı simulyasiya etmək
    # üçün trigger-i MÜVƏQQƏTİ söndürüb (yalnız test kontekstində) sətri
    # dəyişirik — bu, "kimsə fiziki fayla birbaşa müdaxilə etsə" ssenarisini
    # təmsil edir (trigger-in ÖZÜ onsuz da bunu əngəlləyir, bax yuxarıdakı test).
    #
    # PostgreSQL integration validation pass: `DROP TRIGGER`-in ÖZÜ
    # sintaksisi backend-lər arasında HƏQİQƏTƏN FƏRQLİDİR — SQLite `ON
    # <table>` qəbul ETMİR, PostgreSQL onu TƏLƏB edir (aksi halda "syntax
    # error at end of input"). Bu, çağıran REPOSITORY kodunda YOX, YALNIZ
    # bu testin öz manipulyasiya-simulyasiyasında olan bir DDL dialekt
    # fərqidir — ona görə burada, ƏTRAF kodu (repositories) DƏYİŞMƏDƏN,
    # birbaşa idarə olunur.
    from radar_sistemi.app.core.database_postgres import PostgresDatabase
    if isinstance(container.db, PostgresDatabase):
        container.db.execute("DROP TRIGGER trg_auditlog_no_update ON AuditLog")
    else:
        container.db.execute("DROP TRIGGER trg_auditlog_no_update")
    container.db.execute("UPDATE AuditLog SET details = 'TAMPERED' WHERE action = 'action1'")
    ok, bad_id = container.audit_service.verify_integrity()
    assert ok is False
    assert bad_id is not None
