"""tests/e2e/conftest.py — FastAPI TestClient fixture-ları.

Hər test ÖZ, TAM TƏCRİD OLUNMUŞ tətbiq instansı alır: `create_app()`-in
`lifespan`-ı `build_container()`-i (RADAR_ENV=testing -> `:memory:` DB,
bax `conftest.py`) çağırır, ona görə testlər arasında HEÇ bir DB/state
sızması yoxdur — `tests/conftest.py`-dəki `container` fixture-u ilə EYNİ
təcrid zəmanəti."""
import dataclasses

import pytest
from fastapi.testclient import TestClient

from radar_sistemi.app.api.app import create_app
from radar_sistemi.app.config.settings import get_settings


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def low_rate_limit_client():
    """`test_rate_limiting.py` üçün — real testdə 120 sorğu göndərmək
    YERİNƏ, çox aşağı bir hədd ilə tətbiq qurulur."""
    settings = dataclasses.replace(get_settings(), api_rate_limit_per_ip=3, api_rate_limit_window_seconds=60)
    app = create_app(settings=settings)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def superadmin_token(client):
    container = client.app.state.container
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(
        None, "api.superadmin", "Str0ng!Passw0rd#2026", role="SuperAdmin"
    )
    resp = client.post("/api/v1/auth/login",
                        json={"username": "api.superadmin", "password": "Str0ng!Passw0rd#2026"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def readonly_token(client):
    container = client.app.state.container
    container.authorization_service.seed_defaults()
    # bootstrap: ilk hesab actor=None ilə (SuperAdmin) yaradılmalıdır ki,
    # SONRA "ReadOnly" kimi ikinci hesab yarada bilsin.
    container.authentication_service.create_admin(None, "api.bootstrap", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    container.authentication_service.create_admin(
        "api.bootstrap", "api.readonly", "Str0ng!Passw0rd#2026", role="ReadOnly"
    )
    resp = client.post("/api/v1/auth/login",
                        json={"username": "api.readonly", "password": "Str0ng!Passw0rd#2026"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
