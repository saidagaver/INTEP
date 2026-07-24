"""tests/security/test_security.py — hashing/password-policy/tokens/MFA."""
import pytest

from radar_sistemi.app.exceptions import InvalidSessionException, PasswordPolicyException
from radar_sistemi.app.security import (
    create_access_token,
    create_refresh_token,
    generate_numeric_otp,
    generate_totp,
    generate_totp_secret,
    hash_password,
    hash_token,
    new_salt,
    validate_password_strength,
    verify_access_token,
    verify_password,
    verify_totp,
)


def test_hash_password_roundtrip():
    salt = new_salt()
    h = hash_password("MyS3cret!Pass", salt).hex()
    assert verify_password("MyS3cret!Pass", salt.hex(), h)
    assert not verify_password("wrong", salt.hex(), h)


@pytest.mark.parametrize("weak_password", ["short", "alllowercase1!", "ALLUPPERCASE1!", "NoDigitsHere!", "NoSpecial123"])
def test_password_policy_rejects_weak(weak_password):
    with pytest.raises(PasswordPolicyException):
        validate_password_strength(weak_password)


def test_password_policy_accepts_strong():
    validate_password_strength("Str0ng!Passw0rd#2026")  # exception qaldırmamalıdır


def test_access_token_roundtrip():
    token = create_access_token("sess-1", "elvin.mammadov")
    payload = verify_access_token(token)
    assert payload.session_id == "sess-1"
    assert payload.username == "elvin.mammadov"


def test_access_token_tamper_detected():
    token = create_access_token("sess-1", "elvin.mammadov")
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
    with pytest.raises(InvalidSessionException):
        verify_access_token(tampered)


def test_refresh_token_hash_deterministic():
    rt = create_refresh_token()
    assert hash_token(rt) == hash_token(rt)


def test_totp_verifies_correct_and_rejects_wrong():
    secret = generate_totp_secret()
    code = generate_totp(secret)
    assert verify_totp(secret, code)
    assert not verify_totp(secret, "000000" if code != "000000" else "111111")


def test_numeric_otp_has_requested_digit_count():
    assert len(generate_numeric_otp(6)) == 6
    assert generate_numeric_otp(6).isdigit()
