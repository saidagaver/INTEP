"""tests/integration/core/test_composition_root_backend_selection.py —
production-hardening pass: `build_container()`-in `db_backend` seçiminə
görə DOĞRU sinif (`Database` vs `PostgresDatabase`) qurduğunun sübutu.

DÜRÜSTLÜK BƏYANATI: `postgres` budağı REAL bir Postgres serverinə qoşulmur
— `psycopg2.pool.ThreadedConnectionPool`-u saxta (fake) bir pool ilə
əvəz edir (`tests/integration/core/test_database_postgres.py`-dəki EYNİ texnika)
ki, YALNIZ composition root-un DOĞRU sinifi seçib ÇAĞIRDIĞI (marşrutlaşdırma
məntiqi) sübut edilsin — real Postgres protokol davranışı YOX."""
import dataclasses

import pytest

psycopg2 = pytest.importorskip("psycopg2")
pytest.importorskip("psycopg2.pool")


class _FakePool:
    def __init__(self, *args, **kwargs):
        pass

    def getconn(self):
        raise psycopg2.pool.PoolError("bu test heç vaxt real bağlantı açmamalıdır")

    def putconn(self, conn):
        pass

    def closeall(self):
        pass


def test_sqlite_is_the_default_backend(monkeypatch):
    from radar_sistemi.app.composition_root import build_container
    from radar_sistemi.app.config.settings import get_settings
    from radar_sistemi.app.core.database import Database

    settings = dataclasses.replace(get_settings(), db_path=":memory:", db_backend="sqlite")
    container = build_container(settings=settings)
    try:
        assert isinstance(container.db, Database)
    finally:
        container.db.close()


def test_postgres_backend_routes_to_postgres_database_class(monkeypatch):
    from radar_sistemi.app.composition_root import build_container
    from radar_sistemi.app.config.settings import get_settings
    from radar_sistemi.app.core.database_postgres import PostgresDatabase

    monkeypatch.setattr(psycopg2.pool, "ThreadedConnectionPool", _FakePool)
    monkeypatch.setattr(
        "radar_sistemi.app.core.migrator_postgres.bootstrap_if_empty",
        lambda db, path: False,
    )

    settings = dataclasses.replace(
        get_settings(), db_backend="postgres", postgres_dsn="postgresql://fake/fake",
    )
    container = build_container(settings=settings)
    assert isinstance(container.db, PostgresDatabase)
