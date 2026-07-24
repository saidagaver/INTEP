"""
app/repositories/base.py — v5 (Phase 2 §3): Repository Pattern foundation.

Each repository receives the `Database` via DI (created and passed in at
the composition root) — this is the ONLY connection source; repositories
themselves do NOT open/close connections. The service layer no longer
writes `SELECT * FROM X` — it ONLY calls repository methods (see the
module-level README note).
"""

from ..core.db_protocol import DatabaseLike


class BaseRepository:
    def __init__(self, db: DatabaseLike):
        self.db = db
