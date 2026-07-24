from .base import AppException


class AuthenticationException(AppException):
    default_error_code = "AUTHENTICATION_FAILED"
    default_http_status = 401


class InvalidCredentialsException(AuthenticationException):
    default_error_code = "INVALID_CREDENTIALS"

    def __init__(self):
        super().__init__("Invalid username or password")


class AccountLockedException(AuthenticationException):
    default_error_code = "ACCOUNT_LOCKED"

    def __init__(self, lock_until: str):
        super().__init__(f"Account is temporarily locked (until {lock_until})",
                          details={"lock_until": lock_until})


class AccountInactiveException(AuthenticationException):
    default_error_code = "ACCOUNT_INACTIVE"

    def __init__(self):
        super().__init__("Account has been deactivated")


class PasswordExpiredException(AuthenticationException):
    default_error_code = "PASSWORD_EXPIRED"

    def __init__(self):
        super().__init__("Password has expired — it must be changed")


class PasswordPolicyException(AppException):
    default_error_code = "PASSWORD_POLICY_VIOLATION"
    default_http_status = 400


class PasswordReuseException(PasswordPolicyException):
    default_error_code = "PASSWORD_REUSE_NOT_ALLOWED"

    def __init__(self, history_size: int):
        super().__init__(f"None of the last {history_size} passwords may be reused",
                          details={"history_size": history_size})


class InvalidSessionException(AuthenticationException):
    default_error_code = "INVALID_SESSION"

    def __init__(self, reason: str = "session is invalid or has expired"):
        super().__init__(reason)


class AuthorizationException(AppException):
    default_error_code = "AUTHORIZATION_FAILED"
    default_http_status = 403


class PermissionDeniedException(AuthorizationException):
    default_error_code = "PERMISSION_DENIED"

    def __init__(self, username: str, permission: str):
        super().__init__(f"User '{username}' does not have permission '{permission}'",
                          details={"username": username, "permission": permission})


class RateLimitExceededException(AuthenticationException):
    default_error_code = "RATE_LIMIT_EXCEEDED"
    default_http_status = 429

    def __init__(self, retry_hint: str = ""):
        super().__init__(f"Too many attempts — please wait and try again. {retry_hint}".strip())


class MFARequiredException(AuthenticationException):
    default_error_code = "MFA_REQUIRED"

    def __init__(self):
        super().__init__("A second factor (MFA) is required for this account")


class InvalidMFACodeException(AuthenticationException):
    default_error_code = "INVALID_MFA_CODE"

    def __init__(self):
        super().__init__("MFA code is invalid or has expired")
