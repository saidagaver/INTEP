"""tests/integration/services/test_authentication_service.py — login/lockout/policy/
history/MFA/session/refresh (§5)."""
import pytest

from radar_sistemi.app.exceptions import (
    AccountLockedException,
    InvalidCredentialsException,
    InvalidMFACodeException,
    InvalidSessionException,
    MFARequiredException,
    PasswordReuseException,
    PermissionDeniedException,
)
from radar_sistemi.app.security.hashing import (
    DEFAULT_ITERATIONS,
    LEGACY_ITERATIONS,
    hash_password,
    new_salt,
)
from radar_sistemi.app.security.mfa import generate_totp


def test_login_success_returns_tokens(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    result = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    assert result.access_token and result.refresh_token and result.session_id


def test_login_wrong_password_raises(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    with pytest.raises(InvalidCredentialsException):
        container.authentication_service.login("u1", "wrong-password")


def test_login_unknown_user_raises_same_error_as_wrong_password(container):
    # istifadəçi mövcudluğu SIZDIRILMAMALIDIR — eyni exception tipi
    with pytest.raises(InvalidCredentialsException):
        container.authentication_service.login("ghost", "whatever12345!A")


def test_account_locks_after_max_attempts(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    for _ in range(5):
        try:
            container.authentication_service.login("u1", "wrong")
        except InvalidCredentialsException:
            pass
    with pytest.raises(AccountLockedException):
        container.authentication_service.login("u1", "wrong")


def test_password_history_prevents_reuse(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    with pytest.raises(PasswordReuseException):
        container.authentication_service.change_password("u1", "u1", "Str0ng!Passw0rd#2026")


def test_password_change_revokes_sessions(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    container.authentication_service.change_password("u1", "u1", "NewStr0ng!Pass#26")
    with pytest.raises(InvalidSessionException):
        container.authentication_service.verify_session(login.access_token)


def test_mfa_required_and_enforced(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    uri = container.authentication_service.enable_mfa("u1", "u1")
    assert uri.startswith("otpauth://")

    with pytest.raises(MFARequiredException):
        container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")

    admin = container.admin_repository.get_by_username("u1")
    code = generate_totp(admin.mfa_secret)
    result = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026", mfa_code=code)
    assert result.access_token

    with pytest.raises(InvalidMFACodeException):
        container.authentication_service.login("u1", "Str0ng!Passw0rd#2026", mfa_code="000000")


def test_change_password_for_other_account_rejected_without_permission(container):
    """Reconciliation finding (Phase 2B): change_password ƏVVƏLLƏR heç bir kimlik/
    icazə yoxlaması aparmırdı — istənilən aktyor istənilən hesabın parolunu cari
    parolu bilmədən dəyişə bilərdi (hesabın tam ələ keçirilməsi). İndi: yalnız
    hesab SAHİBİ özü, YA DA `CAN_MANAGE_USERS` icazəli aktyor buna qadirdir."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "provisioner", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("provisioner", "victim", "Str0ng!Passw0rd#2026")
    container.authentication_service.create_admin("provisioner", "attacker", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.change_password("attacker", "victim", "H4ck3d!Passw0rd#26")
    # şifrə DƏYİŞMƏMƏLİDİR — köhnə parolla giriş hələ də mümkün olmalıdır
    result = container.authentication_service.login("victim", "Str0ng!Passw0rd#2026")
    assert result.access_token


def test_change_password_for_other_account_succeeds_for_system_admin(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "sysadmin1", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("sysadmin1", "victim", "Str0ng!Passw0rd#2026")
    container.authentication_service.change_password("sysadmin1", "victim", "N3wForced!Passw0rd#26")
    result = container.authentication_service.login("victim", "N3wForced!Passw0rd#26")
    assert result.access_token


def test_enable_mfa_for_other_account_rejected_without_permission(container):
    """Reconciliation finding (Phase 2B): enable_mfa ƏVVƏLLƏR icazə yoxlamırdı —
    hücumçu qurbanın hesabı üçün YENİ (yalnız özünün bildiyi) TOTP sirri yarada
    bilərdi, bu da faktiki MFA-nı ələ keçirmək demək idi."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "provisioner", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("provisioner", "victim", "Str0ng!Passw0rd#2026")
    container.authentication_service.create_admin("provisioner", "attacker", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.enable_mfa("attacker", "victim")
    admin = container.admin_repository.get_by_username("victim")
    assert bool(admin.mfa_enabled) is False


def test_disable_mfa_for_other_account_rejected_without_permission(container):
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "provisioner", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("provisioner", "victim", "Str0ng!Passw0rd#2026")
    container.authentication_service.create_admin("provisioner", "attacker", "Str0ng!Passw0rd#2026", role="ReadOnly")
    container.authentication_service.enable_mfa("victim", "victim")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.disable_mfa("attacker", "victim")
    admin = container.admin_repository.get_by_username("victim")
    assert bool(admin.mfa_enabled) is True


def test_self_service_mfa_and_password_change_still_work(container):
    """Mövcud öz-özünə xidmət (self-service) axını qırılmamalıdır."""
    container.authentication_service.create_admin(None, "u2", "Str0ng!Passw0rd#2026")
    uri = container.authentication_service.enable_mfa("u2", "u2")
    assert uri.startswith("otpauth://")
    container.authentication_service.disable_mfa("u2", "u2")
    admin = container.admin_repository.get_by_username("u2")
    assert bool(admin.mfa_enabled) is False
    container.authentication_service.change_password("u2", "u2", "AnotherStr0ng!Pass#26")
    result = container.authentication_service.login("u2", "AnotherStr0ng!Pass#26")
    assert result.access_token


def test_refresh_token_issues_new_access_token(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    refreshed = container.authentication_service.refresh(login.refresh_token)
    assert refreshed.access_token != login.access_token


def test_refreshed_access_token_actually_verifies(container):
    """Phase 1 audit tapıntısı: `refresh()` ƏVVƏLLƏR yaratdığı access
    token-i KÖHNƏ (dərhal sonra LƏĞV EDİLƏN) `session_id` ilə imzalayırdı —
    qaytarılan token HƏMİŞƏ `verify_session()`-da uğursuz olurdu, sadəcə
    'köhnədən fərqlidir' yoxlaması (yuxarıdakı test) bunu tutmurdu."""
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    refreshed = container.authentication_service.refresh(login.refresh_token)
    payload = container.authentication_service.verify_session(refreshed.access_token)
    assert payload.username == "u1"
    assert payload.session_id == refreshed.session_id


def test_reusing_a_rotated_refresh_token_revokes_all_sessions(container):
    """Production-hardening pass (Phase 7 — refresh token reuse detection).
    Once a refresh token has been used (rotated away), replaying that SAME
    token again is a classic token-theft signal — the correct response is
    to revoke every active session for that user, not just reject the
    single request."""
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")

    first_refresh = container.authentication_service.refresh(login.refresh_token)
    assert first_refresh.access_token  # first use: legitimate, succeeds

    # A second login creates ANOTHER active session for the same user —
    # this is what should get revoked as a precaution.
    other_session = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    assert container.authentication_service.verify_session(other_session.access_token)

    with pytest.raises(InvalidSessionException):
        container.authentication_service.refresh(login.refresh_token)  # REPLAY of the old token

    # The unrelated, still-otherwise-valid session must now be revoked too.
    with pytest.raises(InvalidSessionException):
        container.authentication_service.verify_session(other_session.access_token)
    with pytest.raises(InvalidSessionException):
        container.authentication_service.verify_session(first_refresh.access_token)


def test_using_a_never_issued_refresh_token_does_not_revoke_anything(container):
    """A garbage/never-issued refresh token is just invalid — it must NOT
    trigger the reuse-detection mass-revocation path (there is nothing to
    detect reuse of)."""
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")

    with pytest.raises(InvalidSessionException):
        container.authentication_service.refresh("this-token-was-never-issued")

    # The real, legitimate session must be UNAFFECTED.
    assert container.authentication_service.verify_session(login.access_token)


def test_logout_revokes_session(container):
    container.authentication_service.create_admin(None, "u1", "Str0ng!Passw0rd#2026")
    login = container.authentication_service.login("u1", "Str0ng!Passw0rd#2026")
    container.authentication_service.logout(login.session_id)
    with pytest.raises(InvalidSessionException):
        container.authentication_service.verify_session(login.access_token)


# --- Phase 2, STEP 1 (Option 1): bootstrap-aware create_admin ---

def test_bootstrap_allows_first_admin_creation_without_actor(container):
    """HƏQİQİ ilk-dəfə: sistemdə HEÇ BİR admin yoxdursa, `actor_username=None`
    ilə yaradılma İCAZƏ VERİLMƏLİDİR — çünki bu andan ƏVVƏL CAN_MANAGE_USERS
    icazəsinə malik OLA BİLƏCƏK HEÇ KİM yoxdur."""
    container.authorization_service.seed_defaults()
    assert container.admin_repository.count() == 0
    container.authentication_service.create_admin(None, "first.admin", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    assert container.admin_repository.exists("first.admin") is True
    assert container.admin_repository.count() == 1


def test_bootstrap_path_is_closed_after_first_admin_exists(container):
    """Bootstrap YALNIZ HƏQİQİ ilk-dəfə vəziyyətində keçərlidir — ikinci
    hesab HEÇ BİR aktyor olmadan yaradıla BİLMƏMƏLİDİR, hətta ilk hesabın
    ÖZÜ YARADILDIQDAN dərhal sonra belə."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "first.admin", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.create_admin(None, "second.admin", "Str0ng!Passw0rd#2026")
    assert container.admin_repository.exists("second.admin") is False


def test_create_admin_rejected_for_unauthorized_actor_after_bootstrap(container):
    """Bootstrap-dan sonra: icazəsiz aktyor (CAN_MANAGE_USERS olmadan) YENİ
    hesab yarada BİLMƏMƏLİDİR."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "first.admin", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.create_admin("first.admin", "second.admin", "Str0ng!Passw0rd#2026")
    assert container.admin_repository.exists("second.admin") is False


def test_create_admin_succeeds_for_actor_with_can_manage_users(container):
    """Bootstrap-dan sonra: CAN_MANAGE_USERS icazəli aktyor YENİ hesab yarada
    bilməli və bu, AuditLog-a yazılmalıdır."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "sysadmin1", "Str0ng!Passw0rd#2026", role="SystemAdmin")
    container.authentication_service.create_admin("sysadmin1", "newuser", "Str0ng!Passw0rd#2026", role="ReadOnly")
    assert container.admin_repository.exists("newuser") is True

    audit_rows = container.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action = 'admin_created' AND details LIKE '%target=newuser%'",
        ("sysadmin1",),
    ).fetchall()
    assert len(audit_rows) == 1
    assert "bootstrap=False" in audit_rows[0]["details"]


def test_bootstrap_creation_is_audited_with_bootstrap_flag(container):
    """Bootstrap yaradılışı da AuditLog-a yazılmalıdır (aktyor kimi hesabın
    ÖZÜ istifadə olunur, çünki heç bir xarici aktyor yoxdur), və `bootstrap=True`
    işarəsi ilə fərqləndirilməlidir."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "first.admin", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    audit_rows = container.db.execute(
        "SELECT * FROM AuditLog WHERE actor = ? AND action = 'admin_created'", ("first.admin",)
    ).fetchall()
    assert len(audit_rows) == 1
    assert "bootstrap=True" in audit_rows[0]["details"]


def test_privileged_role_creation_still_protected_after_bootstrap(container):
    """SuperAdmin (və digər yüksək-imtiyazlı rollar) yaratmaq, bootstrap-dan
    sonra, HƏLƏ DƏ CAN_MANAGE_USERS tələb edir — create_admin BURADAN
    imtiyaz-yüksəltmə (privilege-escalation) yolu OLMAMALIDIR. ReadOnly
    aktyor SuperAdmin hesabı yarada BİLMƏMƏLİDİR."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "first.admin", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.create_admin(
            "first.admin", "sneaky.superadmin", "Str0ng!Passw0rd#2026", role="SuperAdmin"
        )
    assert container.admin_repository.exists("sneaky.superadmin") is False


def test_create_admin_has_no_self_target_bypass(container):
    """`change_password`/`enable_mfa`-dən FƏRQLİ olaraq, `create_admin`-də
    `actor_username == username` üçün HEÇ BİR keçid YOXDUR — YENİ hesab
    yaratmaq HƏMİŞƏ ya bootstrap şərtini, ya da `CAN_MANAGE_USERS`-i tələb
    edir. Hesab hələ MÖVCUD OLMADIĞINDAN 'öz hesabını idarə etmək'
    (self-service) məntiqi burada keçərli DEYİL — bunu `actor_username`-i
    hədəflə EYNİ (hər ikisi hələ mövcud olmayan) ad etməklə 'aldatmaq'
    mümkün DEYİL."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "first.admin", "Str0ng!Passw0rd#2026", role="ReadOnly")
    with pytest.raises(PermissionDeniedException):
        container.authentication_service.create_admin("brand.new", "brand.new", "Str0ng!Passw0rd#2026")
    assert container.admin_repository.exists("brand.new") is False


# --- Phase 2F: safe password-hash work-factor upgrade ---

def _insert_legacy_hash_admin(container, username, password):
    """Test helper: simulyasiya edir ki, bu hesab KÖHNƏ (LEGACY_ITERATIONS =
    100,000) iş-amili ilə yaradılıb — `create_admin`-dən İSTİFADƏ ETMİR,
    çünki o artıq YENİ, güclü sabiti verir. Bunun əvəzinə, birbaşa repository
    çağırışı ilə "tarixi" bir hesab simulyasiya edirik."""
    salt = new_salt()
    pw_hash = hash_password(password, salt, LEGACY_ITERATIONS).hex()
    container.admin_repository.create(username, pw_hash, salt.hex(), None, None, LEGACY_ITERATIONS)


def test_new_admin_accounts_get_current_strong_iteration_count(container):
    """Phase 2F: YENİ yaradılan hesablar HƏMİŞƏ cari (güclü) iş-amili
    almalıdır — köhnə, aşağı sabit YOXDUR."""
    container.authentication_service.create_admin(None, "newacc", "Str0ng!Passw0rd#2026")
    admin = container.admin_repository.get_by_username("newacc")
    assert admin.hash_iterations == DEFAULT_ITERATIONS
    assert DEFAULT_ITERATIONS > LEGACY_ITERATIONS  # sabit HƏQİQƏTƏN güclənib, geriləməyib


def test_legacy_iteration_hash_can_still_be_verified_and_login_succeeds(container):
    """Phase 2F: köhnə (LEGACY_ITERATIONS) iş-amili ilə yaradılmış bir hesab
    HƏLƏ DƏ öz DOĞRU parolu ilə uğurla giriş edə bilməlidir — 'sadəcə sabiti
    artırmaq' KÖHNƏ hesabları KİLİDLƏMƏMƏLİDİR."""
    _insert_legacy_hash_admin(container, "legacy.user", "OldStr0ng!Passw0rd#20")
    admin_before = container.admin_repository.get_by_username("legacy.user")
    assert admin_before.hash_iterations == LEGACY_ITERATIONS

    result = container.authentication_service.login("legacy.user", "OldStr0ng!Passw0rd#20")
    assert result.access_token


def test_legacy_hash_is_lazily_upgraded_on_successful_login(container):
    """Phase 2F əsas tələb: uğurlu giriş, arxa planda, SÜKUTLA hesabı YENİ,
    güclü iş-amilinə YÜKSƏLDİR — istifadəçi heç nə hiss etmir, məcburi
    sıfırlama YOXDUR."""
    _insert_legacy_hash_admin(container, "legacy.user2", "OldStr0ng!Passw0rd#20")
    admin_before = container.admin_repository.get_by_username("legacy.user2")
    old_hash, old_salt = admin_before.password_hash, admin_before.salt

    container.authentication_service.login("legacy.user2", "OldStr0ng!Passw0rd#20")

    admin_after = container.admin_repository.get_by_username("legacy.user2")
    assert admin_after.hash_iterations == DEFAULT_ITERATIONS
    assert admin_after.password_hash != old_hash  # yenidən hash-lənib (yeni duz da)
    assert admin_after.salt != old_salt


def test_login_still_works_immediately_after_lazy_rehash(container):
    """Rehash-dan SONRA, EYNİ parolla İKİNCİ giriş də uğurlu olmalıdır —
    yenidən hash-lənmə prosesi özü giriş imkanını POZMAMALIDIR."""
    _insert_legacy_hash_admin(container, "legacy.user3", "OldStr0ng!Passw0rd#20")
    container.authentication_service.login("legacy.user3", "OldStr0ng!Passw0rd#20")  # 1-ci: rehash tetiklenir
    result = container.authentication_service.login("legacy.user3", "OldStr0ng!Passw0rd#20")  # 2-ci: YENİ hash ilə
    assert result.access_token


def test_lazy_rehash_does_not_reset_password_expiry_or_history(container):
    """Rehash EYNİ parolun YENİDƏN hash-lənməsidir, parol DƏYİŞİKLİYİ DEYİL —
    ona görə `password_changed_at`/vaxtı bitmə tarixinə TOXUNULMAMALIDIR və
    PasswordHistory-yə YENİ sətir ƏLAVƏ EDİLMƏMƏLİDİR."""
    _insert_legacy_hash_admin(container, "legacy.user4", "OldStr0ng!Passw0rd#20")
    admin_before = container.admin_repository.get_by_username("legacy.user4")
    history_before = container.db.execute(
        "SELECT COUNT(*) AS c FROM PasswordHistory WHERE username = ?", ("legacy.user4",)
    ).fetchone()["c"]

    container.authentication_service.login("legacy.user4", "OldStr0ng!Passw0rd#20")

    admin_after = container.admin_repository.get_by_username("legacy.user4")
    assert admin_after.password_changed_at == admin_before.password_changed_at
    history_after = container.db.execute(
        "SELECT COUNT(*) AS c FROM PasswordHistory WHERE username = ?", ("legacy.user4",)
    ).fetchone()["c"]
    assert history_after == history_before  # rehash tarixçəyə YENİ sətir əlavə etmir


def test_password_reuse_detection_works_across_legacy_and_current_iterations(container):
    """Phase 2F: parol-təkrar yoxlaması, tarixçədəki hər sətrin ÖZ
    `hash_iterations` dəyərini düzgün istifadə etməlidir — əks halda köhnə
    iş-amili ilə saxlanılan tarixi hash-lər YANLIŞ olaraq 'təkrar deyil' kimi
    qəbul edilə bilər (yoxlama sükutla KEÇƏRDİ, halbuki parol HƏQİQƏTƏN
    təkrardır)."""
    _insert_legacy_hash_admin(container, "legacy.user5", "OldStr0ng!Passw0rd#20")
    # add_password_history-ni birbaşa çağırırıq ki, LEGACY_ITERATIONS ilə
    # saxlanılan "əvvəlki parol" tarixçəsini simulyasiya edək
    salt = new_salt()
    old_pw_hash = hash_password("PreviousStr0ng!Pass#19", salt, LEGACY_ITERATIONS).hex()
    container.admin_repository.add_password_history("legacy.user5", old_pw_hash, salt.hex(), LEGACY_ITERATIONS)

    with pytest.raises(PasswordReuseException):
        container.authentication_service.change_password(
            "legacy.user5", "legacy.user5", "PreviousStr0ng!Pass#19"
        )


def test_change_password_always_uses_current_strong_iterations(container):
    """`change_password` ilə YARADILAN yeni hash HƏMİŞƏ cari (güclü) iş-amili
    istifadə etməlidir, hətta hesab ƏVVƏLKİ KÖHNƏ sabitlə yaradılmış olsa
    belə — 'parol dəyişikliyi' TƏBİİ bir yüksəltmə fürsətidir."""
    _insert_legacy_hash_admin(container, "legacy.user6", "OldStr0ng!Passw0rd#20")
    container.authentication_service.change_password(
        "legacy.user6", "legacy.user6", "BrandNewStr0ng!Pass#26"
    )
    admin = container.admin_repository.get_by_username("legacy.user6")
    assert admin.hash_iterations == DEFAULT_ITERATIONS
    result = container.authentication_service.login("legacy.user6", "BrandNewStr0ng!Pass#26")
    assert result.access_token
