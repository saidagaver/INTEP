"""
app/exceptions/base.py — v5 (Phase 2 §14): Custom Exception Hierarchy.

PREVIOUS STATE: the system had only ONE custom exception (`AuthError`).
The repository/service layers passed lower-level errors (e.g.
`sqlite3.IntegrityError`) "bare" up to the layer above — the caller
could not tell precisely what had gone wrong (database, validation,
permissions).

NEW SYSTEM: all custom exceptions derive from `AppException` and carry
STRUCTURED information: `error_code` (machine-readable, for logs/API
responses), a human-readable message, and optional `details` (a dict —
debug context, e.g. which table/field). This will in future allow the
`api_gateway` layer to map each exception type directly to the
appropriate HTTP status code (400/401/403/404/409/500) (see
`to_http_status()`).
"""
from typing import Any, Dict, Optional


class AppException(Exception):
    """Root of all application-level errors. NOT USED directly — each
    layer (auth/db/validation/domain) uses its own subclass."""

    #: overridden by subclasses; the API layer can map this to an HTTP status.
    default_error_code: str = "APP_ERROR"
    default_http_status: int = 500

    def __init__(self, message: str, *, error_code: Optional[str] = None,
                 details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code or self.default_error_code
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {"error_code": self.error_code, "message": self.message, "details": self.details}

    def __str__(self) -> str:
        return f"[{self.error_code}] {self.message}"
