"""tests/e2e/test_rate_limiting.py — Phase 1 audit / docs/security.md
§14 tapıntısı: "`RateLimiter` API qatı qurulanda hər endpoint üçün tətbiq
edilə bilər" — bu, o vədin HƏQİQƏTƏN yerinə yetirildiyinin sübutudur."""
from radar_sistemi.app.models.entities import RadarEntity


def _login_superadmin(client) -> str:
    from radar_sistemi.app.config.law_data import SEED_LAW_ARTICLES

    container = client.app.state.container
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "rl.superadmin", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    for code, article_no, desc, fine, points in SEED_LAW_ARTICLES:
        container.law_service.seed_if_absent(code, article_no, desc, fine, points, "2020-01-01T00:00:00+04:00")
    road_id = container.road_repository.add_road("RL Test Road")
    container.radar_repository.upsert(RadarEntity(radar_code="RADAR-RL-1", road_id=road_id,
                                                     sequence_no=1, speed_limit=90))
    resp = client.post("/api/v1/auth/login", json={"username": "rl.superadmin", "password": "Str0ng!Passw0rd#2026"})
    return resp.json()["access_token"]


def test_write_endpoint_is_rate_limited_per_ip(low_rate_limit_client):
    """`low_rate_limit_client` fixture-u `api_rate_limit_per_ip=3` ilə
    qurulub — 4-cü ardıcıl sorğu 429 almalıdır."""
    token = _login_superadmin(low_rate_limit_client)
    headers = {"Authorization": f"Bearer {token}"}

    statuses = []
    for i in range(4):
        resp = low_rate_limit_client.post("/api/v1/passes", headers=headers, json={
            "plate": f"10 AA 00{i}", "radar_code": "RADAR-RL-1", "instant_speed": 100,
            "timestamp": f"2026-07-10T09:0{i}:00+04:00",
        })
        statuses.append(resp.status_code)

    assert statuses[:3] == [202, 202, 202]
    assert statuses[3] == 429


def test_refresh_endpoint_is_rate_limited_per_ip(low_rate_limit_client):
    """Final readiness pass tapıntısı: `/auth/refresh` ƏVVƏLLƏR heç bir
    per-IP rate limitə malik DEYİLDİ (bax `api/routers/auth.py`-dəki
    düzəliş şərhi) — indi qalan yazma endpoint-ləri ilə EYNİ
    `enforce_api_rate_limit` tətbiq olunur. Etibarsız (naməlum) refresh
    token-lərlə belə, 4-cü ardıcıl sorğu 429 almalıdır — limit token-in
    DOĞRULUĞUNDAN ƏVVƏL yoxlanılır."""
    statuses = []
    for _ in range(4):
        resp = low_rate_limit_client.post("/api/v1/auth/refresh",
                                           json={"refresh_token": "obviously-invalid-token"})
        statuses.append(resp.status_code)

    assert statuses[3] == 429
    assert all(s in (401, 400, 422) for s in statuses[:3])  # etibarsız token -> rate limitdən ƏVVƏL rədd edilir


def test_rate_limit_response_has_structured_error_envelope(low_rate_limit_client):
    token = _login_superadmin(low_rate_limit_client)
    headers = {"Authorization": f"Bearer {token}"}
    for i in range(3):
        low_rate_limit_client.post("/api/v1/passes", headers=headers, json={
            "plate": f"20 BB 00{i}", "radar_code": "RADAR-RL-1", "instant_speed": 100,
            "timestamp": f"2026-07-10T10:0{i}:00+04:00",
        })
    resp = low_rate_limit_client.post("/api/v1/passes", headers=headers, json={
        "plate": "20 BB 999", "radar_code": "RADAR-RL-1", "instant_speed": 100,
    })
    assert resp.status_code == 429
    assert resp.json()["error"]["error_code"] == "RATE_LIMIT_EXCEEDED"
