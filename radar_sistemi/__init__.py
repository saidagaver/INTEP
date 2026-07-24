"""
radar_sistemi — Smart Radar and Centralized Traffic Enforcement System.

v5 (Phase 2 — Full Refactoring of the Backend Architecture): all
business logic now lives under `radar_sistemi.app`, split into Clean
Architecture layers (`repositories/`, `services/`, `models/`,
`schemas/`, `security/`, `validators/`, `core/`, `events/`, `workers/`,
`middleware/`, `config/`, `exceptions/`).

USAGE (see main.py):
    from radar_sistemi import build_container
    from radar_sistemi.app.schemas import PassEventDTO

    container = build_container()
    container.traffic_processing_service.process_pass(PassEventDTO(...))

v3.1/v4's (Phase 1) free-function modules (`process_pass()`,
`amend_law_article()`, etc.) have been FULLY migrated into
`radar_sistemi.app` and are NO LONGER kept separately (see the Phase 2
audit — the `radar_sistemi.legacy` package was removed since it had
ZERO consumers; see version-control history for historical context).
"""
from .app.composition_root import Container, build_container

__all__ = ["build_container", "Container"]
