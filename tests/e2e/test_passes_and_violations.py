"""tests/e2e/test_passes_and_violations.py — radar keçid daxiletməsi
(`POST /api/v1/passes`) tam HTTP zəncirini `TrafficProcessingService.
process_pass()`-ə bağlayır, `GET /api/v1/violations` isə nəticəni (real
DB-level pagination ilə) geri qaytarır."""
import pytest


def _seed_radar(container):
    from radar_sistemi.app.config.law_data import SEED_LAW_ARTICLES
    from radar_sistemi.app.models.entities import RadarEntity

    for code, article_no, desc, fine, points in SEED_LAW_ARTICLES:
        container.law_service.seed_if_absent(code, article_no, desc, fine, points, "2020-01-01T00:00:00+04:00")

    road_id = container.road_repository.add_road("API Test Road")
    container.radar_repository.upsert(RadarEntity(radar_code="RADAR-API-1", road_id=road_id,
                                                     sequence_no=1, speed_limit=90))


def test_submitting_a_speeding_pass_creates_a_violation_visible_via_api(client, superadmin_token):
    container = client.app.state.container
    _seed_radar(container)
    headers = {"Authorization": f"Bearer {superadmin_token}"}

    resp = client.post("/api/v1/passes", headers=headers, json={
        "plate": "77 XY 777", "radar_code": "RADAR-API-1", "instant_speed": 130,
    })
    assert resp.status_code == 202, resp.text
    assert resp.json()["status"] == "accepted"

    resp = client.get("/api/v1/violations", headers=headers, params={"plate": "77 XY 777"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["plate"] == "77 XY 777"
    assert body["items"][0]["violation_type"] == "instant_speed"


def test_duplicate_pass_submission_is_idempotent_via_api(client, superadmin_token):
    """Phase 1 audit tapıntısı (dedup/idempotency) — HTTP sərhədində DƏ
    təkrarlanan göndərmə TƏKRAR pozuntu yaratmamalıdır."""
    container = client.app.state.container
    _seed_radar(container)
    headers = {"Authorization": f"Bearer {superadmin_token}"}
    payload = {"plate": "88 ZZ 888", "radar_code": "RADAR-API-1", "instant_speed": 120,
               "timestamp": "2026-07-10T09:00:00+04:00"}

    r1 = client.post("/api/v1/passes", headers=headers, json=payload)
    r2 = client.post("/api/v1/passes", headers=headers, json=payload)
    assert r1.status_code == 202
    assert r2.status_code == 202  # idempotent no-op, XƏTA DEYİL

    resp = client.get("/api/v1/violations", headers=headers, params={"plate": "88 ZZ 888"})
    assert resp.json()["total"] == 1  # TƏKRAR yaradılmayıb


def test_getting_a_nonexistent_violation_returns_structured_404(client, superadmin_token):
    headers = {"Authorization": f"Bearer {superadmin_token}"}
    resp = client.get("/api/v1/violations/999999", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["error_code"] == "ENTITY_NOT_FOUND"


def test_violations_list_is_paginated(client, superadmin_token):
    container = client.app.state.container
    _seed_radar(container)
    headers = {"Authorization": f"Bearer {superadmin_token}"}
    for i in range(5):
        client.post("/api/v1/passes", headers=headers, json={
            "plate": f"10 AA 00{i}", "radar_code": "RADAR-API-1", "instant_speed": 150,
            "timestamp": f"2026-07-10T09:0{i}:00+04:00",
        })

    resp = client.get("/api/v1/violations", headers=headers, params={"limit": 2, "offset": 0})
    body = resp.json()
    assert body["total"] == 5
    assert len(body["items"]) == 2
    assert body["limit"] == 2
    assert body["offset"] == 0


def test_submitting_a_pass_without_auth_is_rejected(client):
    resp = client.post("/api/v1/passes", json={
        "plate": "10 AA 001", "radar_code": "RADAR-API-1", "instant_speed": 100,
    })
    assert resp.status_code == 401


@pytest.mark.parametrize("instant_speed", [-5, 0])
def test_invalid_instant_speed_is_rejected_with_422(client, superadmin_token, instant_speed):
    headers = {"Authorization": f"Bearer {superadmin_token}"}
    resp = client.post("/api/v1/passes", headers=headers, json={
        "plate": "10 AA 001", "radar_code": "RADAR-API-1", "instant_speed": instant_speed,
    })
    assert resp.status_code == 422
    assert resp.json()["error"]["error_code"] == "REQUEST_VALIDATION_ERROR"
