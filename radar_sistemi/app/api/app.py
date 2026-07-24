"""
app/api/app.py — FastAPI application factory for the Intelligent
National Traffic Enforcement Platform HTTP API.

The dependency-injection container (`build_container()`) is constructed
exactly once per process lifetime (`lifespan`) — the composition root
itself does not change, it is invoked once at HTTP process startup
(pending database migrations are also applied automatically at this
point, see `composition_root.build_container(run_migrations=True)`).

Local development:
    uvicorn radar_sistemi.app.api.app:app --reload

Production deployment (see docs/infrastructure.md §3): run multiple
worker processes behind a reverse proxy (nginx/Traefik/cloud load
balancer) with `RADAR_ENV=production` and all required secrets
(`RADAR_TOKEN_SIGNING_KEY`, etc.) supplied as environment variables —
see docs/product/12-configuration.md for the full configuration
reference.
"""
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI

from ..composition_root import build_container
from ..config.settings import Settings
from .errors import register_exception_handlers
from .middleware import CorrelationIdMiddleware
from .rate_limit import build_api_rate_limiter
from .routers import auth, health, metrics, passes, security, violations


def _make_lifespan(settings: Optional[Settings]):
    @asynccontextmanager
    async def _lifespan(app: FastAPI):
        container = build_container(settings=settings)
        app.state.container = container
        app.state.api_rate_limiter = build_api_rate_limiter(container.settings)
        yield
        # The database connection pool is closed gracefully when the ASGI
        # server shuts down (SIGTERM/Ctrl+C). Background workers
        # (`scripts/run_worker.py`) run as a separate process and are not
        # covered here — they have their own SIGTERM handler (see that
        # module's `_stop` function).
        container.db.close()
    return _lifespan


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """`settings` is intended for tests only (e.g. a lower rate-limit
    threshold). When omitted, `build_container()` reads configuration from
    the environment (`get_settings()`) — the normal production/development
    path."""
    app = FastAPI(
        title="Intelligent National Traffic Enforcement Platform API",
        description=(
            "HTTP API for the Intelligent National Traffic Enforcement Platform — "
            "radar/camera event ingestion, violation processing, evidence "
            "integrity, identity and access management, and operational "
            "reporting. See /health/live and /health/ready for liveness and "
            "readiness probes, and /metrics for Prometheus metrics."
        ),
        version="4.0.0",
        lifespan=_make_lifespan(settings),
    )
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(passes.router, prefix="/api/v1")
    app.include_router(violations.router, prefix="/api/v1")
    app.include_router(security.router, prefix="/api/v1")

    return app


app = create_app()
