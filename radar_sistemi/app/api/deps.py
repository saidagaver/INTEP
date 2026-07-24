"""
app/api/deps.py — FastAPI dependency injection helpers.

This module CONNECTS the composition root (`build_container()`) to the
HTTP layer — it does NOT CARRY any business logic ITSELF, it ONLY
provides access from the `Request` (header/state) to the existing
services. The container is built ONCE for the LIFETIME of the
application in `app.py` (`lifespan`) — it is NOT REBUILT FOR every
request.
"""
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..composition_root import Container
from ..exceptions import InvalidSessionException

_bearer_scheme = HTTPBearer(auto_error=False)


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_client_ip(request: Request) -> str:
    """The FIRST value of `X-Forwarded-For` (for deployments behind a
    reverse proxy), OR the direct connection IP if absent. The existing
    `login_rate_limiter`/account-lockout mechanism ALREADY expects the
    IP in this format."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_current_actor(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> str:
    """Validates the `Authorization: Bearer <access_token>` header with
    `AuthenticationService.verify_session()` (an existing, already tested
    component — NO NEW authentication LOGIC is written HERE). Raises
    `InvalidSessionException` if invalid/absent — the global error
    handler (see `errors.py`) converts this to a 401."""
    if credentials is None:
        raise InvalidSessionException("Authorization: Bearer <token> başlığı tələb olunur")
    container = get_container(request)
    payload = container.authentication_service.verify_session(credentials.credentials)
    return payload.username


@dataclass
class PageParams:
    limit: int
    offset: int


def pagination(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


def get_request_id(x_request_id: Optional[str] = Header(default=None)) -> Optional[str]:
    """The caller MAY provide ITS OWN correlation ID (`X-Request-ID`)
    (e.g. an upstream API gateway) — if absent, `middleware.py` creates
    one ITSELF."""
    return x_request_id
