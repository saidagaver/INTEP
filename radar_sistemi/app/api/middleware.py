"""
app/api/middleware.py — ASGI middleware that binds EVERY HTTP request to
`core/context.py: RequestContext`.

Phase 1 audit finding: the `RequestContext`/correlation-ID mechanism was
ALREADY WRITTEN AND USED in `TrafficProcessingService.process_pass()`,
BUT "other entry points (e.g. IAM operations) do not yet use it" (see
docs/security.md §15) — this HTTP layer NOW does this AUTOMATICALLY for
EVERY request, with NO NEED for the calling endpoint code to do anything
EXTRA."""
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from ..core.context import RequestContext
from ..core.logger import get_logger
from ..core.metrics import http_request_duration_seconds, http_requests_total
from ..utils.id_utils import new_request_id

logger = get_logger("api.request")


def _route_template(request: Request) -> str:
    """For the metric LABEL, uses the matched ROUTE TEMPLATE (e.g.
    `/api/v1/violations/{violation_id}`) instead of `request.url.path` —
    otherwise every distinct ID appearing in the raw path would blow up
    the LABEL CARDINALITY (a classic Prometheus antipattern). If no
    route matches (404), the raw path is used (safe, since it has NO
    path parameters)."""
    route = request.scope.get("route")
    if route is not None and hasattr(route, "path"):
        return route.path
    return request.url.path


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or new_request_id()
        client_ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() \
            or (request.client.host if request.client else None)
        user_agent = request.headers.get("user-agent")

        start = time.monotonic()
        with RequestContext(ip=client_ip, browser=user_agent, request_id=request_id):
            try:
                response = await call_next(request)
            except Exception:
                duration_ms = (time.monotonic() - start) * 1000
                logger.exception(
                    f"request_id={request_id} method={request.method} path={request.url.path} "
                    f"duration_ms={duration_ms:.1f} unexpected error"
                )
                http_requests_total.labels(method=request.method, path=_route_template(request),
                                            status="500").inc()
                raise
        duration_seconds = time.monotonic() - start
        response.headers["X-Request-ID"] = request_id
        # Staging-readiness pass (security review): basic defense-in-depth
        # HTTP headers. DELIBERATELY NOT INCLUDED HERE: `Strict-
        # Transport-Security` (that is the responsibility of the
        # reverse-proxy layer that TERMINATES TLS — the application
        # ITSELF does not terminate TLS, see README/docs "HTTPS
        # termination"), `Content-Security-Policy` (that is for
        # applications SERVING HTML/JS — this is a PURE JSON API, CSP
        # would be meaningless here).
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        logger.info(
            f"request_id={request_id} method={request.method} path={request.url.path} "
            f"status={response.status_code} duration_ms={duration_seconds * 1000:.1f}"
        )
        route_template = _route_template(request)
        http_requests_total.labels(method=request.method, path=route_template,
                                    status=str(response.status_code)).inc()
        http_request_duration_seconds.labels(method=request.method, path=route_template).observe(duration_seconds)
        return response
