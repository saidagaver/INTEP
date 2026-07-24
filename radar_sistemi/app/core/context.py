"""
app/core/context.py — v5: request-level context (the HTTP layer does not
exist yet, but the LAYER is ready for AuditService to automatically
populate fields like ip/browser/device/session_id/request_id).

`contextvars` is used so that, in the future, in an asynchronous/
multi-threaded `api_gateway` layer, EACH request carries its own context
(without getting mixed up with others) — chosen over thread-local because
it also works correctly with asyncio.

USAGE (see `middleware/context_middleware.py`):
    with RequestContext(ip="1.2.3.4", session_id="sess-1"):
        ...  # inside this block, current_context() returns these values
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Optional

from ..utils.id_utils import new_request_id


@dataclass(frozen=True)
class ContextData:
    ip: Optional[str] = None
    browser: Optional[str] = None
    device: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    actor: Optional[str] = None


_current: ContextVar[ContextData] = ContextVar("radar_request_context", default=ContextData())


@contextmanager
def RequestContext(*, ip: Optional[str] = None, browser: Optional[str] = None,
                    device: Optional[str] = None, session_id: Optional[str] = None,
                    request_id: Optional[str] = None, actor: Optional[str] = None):
    """Context manager — the previous value is RESTORED when the block
    ends (nested use is possible)."""
    data = ContextData(
        ip=ip, browser=browser, device=device,
        session_id=session_id, request_id=request_id or new_request_id(), actor=actor,
    )
    token = _current.set(data)
    try:
        yield data
    finally:
        _current.reset(token)


def current_context() -> ContextData:
    return _current.get()


def set_actor(username: str) -> None:
    """For adding `actor` to the current context AFTER authentication
    (once we know who we are)."""
    data = replace(_current.get(), actor=username)
    _current.set(data)
