"""
app/middleware/audit_middleware.py — v5: a wrapper (decorator/context
manager) that automatically times a call (duration_ms) and, on error,
writes it to the AuditService with error_code/stack_trace. Eliminates
the REPETITION of manually writing try/except+audit for EACH service
method (DRY, §21).
"""
import time
import traceback
from functools import wraps
from typing import Callable

from ..exceptions import AppException
from ..services.audit_service import AuditService


def audited(action: str, audit_service_attr: str = "audit_service"):
    """`@audited("do_something")` — the decorated method's `self` must
    have `audit_service_attr` (default `self.audit_service`)."""
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(self, actor_username: str, *args, **kwargs):
            audit_service: AuditService = getattr(self, audit_service_attr)
            start = time.monotonic()
            try:
                result = func(self, actor_username, *args, **kwargs)
                duration_ms = (time.monotonic() - start) * 1000
                audit_service.log(actor_username, action, success=True, duration_ms=duration_ms)
                return result
            except AppException as exc:
                duration_ms = (time.monotonic() - start) * 1000
                audit_service.log(actor_username, action, str(exc), success=False,
                                   duration_ms=duration_ms, error_code=exc.error_code)
                raise
            except Exception as exc:
                duration_ms = (time.monotonic() - start) * 1000
                audit_service.log(actor_username, action, str(exc), success=False,
                                   duration_ms=duration_ms, error_code="UNEXPECTED_ERROR",
                                   stack_trace=traceback.format_exc())
                raise
        return wrapper
    return decorator
