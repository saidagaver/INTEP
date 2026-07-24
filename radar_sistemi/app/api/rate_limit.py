"""
app/api/rate_limit.py — per-IP rate limiting for the HTTP layer.

Phase 1 audit finding / docs/security.md §14: "`RateLimiter` is a
reusable component (used in the login flow; when the API layer is
built, the SAME component can be applied to every endpoint)". This
module does EXACTLY that — NO NEW rate-limiting algorithm is written,
the existing, already-tested `security/rate_limiter.py: RateLimiter` is
wired into the HTTP endpoints.

`/auth/login` ITSELF already uses `login_rate_limiter` inside
`AuthenticationService.login()` (unchanged) — this module is a SEPARATE,
GENERAL API rate limiter for the OTHER (write) endpoints.

NOTE: the limiter is stored on `app.state` (NOT a MODULE-level global) —
every `create_app()` call (each test/process) gets its own INDEPENDENT
limiter, otherwise state would LEAK between tests (see `lifespan` in
`create_app()`)."""
from fastapi import Request

from ..exceptions import RateLimitExceededException
from ..security.rate_limiter import RateLimiter
from .deps import get_client_ip, get_container


def build_api_rate_limiter(settings) -> RateLimiter:
    return RateLimiter(max_events=settings.api_rate_limit_per_ip,
                        window_seconds=settings.api_rate_limit_window_seconds)


def enforce_api_rate_limit(request: Request) -> None:
    """Per-IP sliding-window limit for general (login-EXCLUDED) write
    endpoints. Raises `RateLimitExceededException` (429) if exceeded."""
    container = get_container(request)
    limiter: RateLimiter = request.app.state.api_rate_limiter
    ip = get_client_ip(request)
    if not limiter.is_allowed(ip):
        raise RateLimitExceededException(f"{container.settings.api_rate_limit_window_seconds}s sonra yenidən cəhd edin")
    limiter.record(ip)
