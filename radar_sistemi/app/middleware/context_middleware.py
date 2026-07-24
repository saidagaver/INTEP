"""
app/middleware/context_middleware.py — v5: since the HTTP layer
(api_gateway) does not yet exist, this is NOT "real" middleware (it is
not hooked into a WSGI/ASGI chain) — it is a FUNCTION that the future
`api_gateway` will call for EVERY request.

Phase 2 (P2, Observability): currently, MORE THAN this, `core.context.
RequestContext` is used DIRECTLY — see
`services/traffic_processing_service.py: process_pass()` for a live
example of the correlation-ID mechanism, the ONLY COMPLETE "processing
of one event" unit-of-work operation in the system. This function
(`with_request_context`) is a wrapped form of the SAME logic for the
future HTTP layer.
"""
from contextlib import contextmanager
from typing import Optional

from ..core.context import RequestContext


@contextmanager
def with_request_context(*, ip: Optional[str] = None, browser: Optional[str] = None,
                          device: Optional[str] = None, session_id: Optional[str] = None):
    """In the future HTTP layer: ip/user-agent/session will be extracted
    from `request.headers` and passed in here. For now, it is for manual
    invocation."""
    with RequestContext(ip=ip, browser=browser, device=device, session_id=session_id) as ctx:
        yield ctx
