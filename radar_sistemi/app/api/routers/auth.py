"""app/api/routers/auth.py — login/refresh/logout. ALL THREE call
existing, already-tested `AuthenticationService` methods — NO NEW
authentication LOGIC is written HERE."""
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ...composition_root import Container
from ...exceptions import InvalidSessionException
from ...security.tokens import verify_access_token
from ..deps import get_client_ip, get_container
from ..rate_limit import enforce_api_rate_limit
from ..schemas import LoginRequest, LoginResponse, RefreshRequest

_bearer_scheme = HTTPBearer(auto_error=False)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, container: Container = Depends(get_container)) -> LoginResponse:
    """The IP-based brute-force limit (`login_rate_limiter`) AND the
    per-account lockout (`Admin.failed_attempts`/`lock_until`) are
    ALREADY applied INSIDE `AuthenticationService.login()` ITSELF (see
    `services/authentication_service.py`) — NOTHING EXTRA is written
    here, it is simply wired to HTTP."""
    result = container.authentication_service.login(
        payload.username, payload.password, ip=get_client_ip(request),
        browser=request.headers.get("user-agent"), device=payload.device,
        device_fingerprint=payload.device_fingerprint, mfa_code=payload.mfa_code,
    )
    return LoginResponse(username=result.username, session_id=result.session_id,
                          access_token=result.access_token, refresh_token=result.refresh_token)


@router.post("/refresh", response_model=LoginResponse, dependencies=[Depends(enforce_api_rate_limit)])
def refresh(payload: RefreshRequest, container: Container = Depends(get_container)) -> LoginResponse:
    """Final readiness pass (staging-prep security review): PREVIOUSLY
    this endpoint had NO per-IP rate limit at all — INCONSISTENT with
    `/login` (service-internal) AND `/passes` (this HTTP-level
    `enforce_api_rate_limit`). Guessing the raw refresh token in advance
    is computationally infeasible (`secrets.token_urlsafe(48)`, ~384 bits
    of entropy) — BUT without a rate limit this endpoint was STILL
    exposed to DoS-like request floods AND unnecessary DB lookup load,
    which "defense in depth" requires guarding against. Now the SAME
    per-IP sliding-window limit as the rest of the API is applied."""
    result = container.authentication_service.refresh(payload.refresh_token)
    return LoginResponse(username=result.username, session_id=result.session_id,
                          access_token=result.access_token, refresh_token=result.refresh_token)


@router.post("/logout", status_code=204)
def logout(container: Container = Depends(get_container),
           credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme)) -> None:
    if credentials is None:
        raise InvalidSessionException("Authorization: Bearer <token> başlığı tələb olunur")
    payload = verify_access_token(credentials.credentials)  # signature/expiry check (cheap, no DB)
    container.authentication_service.logout(payload.session_id)
