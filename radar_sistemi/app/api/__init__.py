"""
app/api — Phase 1 audit finding: this directory was PREVIOUSLY
DELIBERATELY EMPTY (see README "Path to production", docs/architecture.md
"What's MISSING"). Since `composition_root.build_container()` was
already READY, this was the SOLE integration point for wiring the HTTP
layer (FastAPI) IN HERE.

This package provides the HTTP layer as a wrapper AROUND the composition
root, without modifying it (`app/api/deps.py: get_container`): versioned
REST (`/api/v1`), RBAC (existing `require_permission`/
`AuthorizationService`), rate limiting (existing
`security/rate_limiter.py: RateLimiter`), correlation ID (existing
`core/context.py: RequestContext`), and structured error responses
(existing `exceptions/*.py: AppException.to_dict()/default_http_status`)
— ALL of these are ALREADY EXISTING components, this layer ONLY WIRES
them to HTTP.

To run: `uvicorn radar_sistemi.app.api.app:app` or
`python -m radar_sistemi.app.api` (see `app.py`).

NOTE (IMPORTANT, not yet IMPLEMENTED): authentication of DEVICES such as
radars/cameras to `/api/v1/passes` CURRENTLY uses the SAME mechanism as
a HUMAN admin session token — in real production, this should be a
SEPARATE, device-level credential based on the existing
`DeviceIdentityService`/API Client registration (see `services/
device_identity_service.py`). This is NOT a CODE DEFECT, it is an
openly acknowledged integration point left for later.
"""
from .app import create_app

__all__ = ["create_app"]
