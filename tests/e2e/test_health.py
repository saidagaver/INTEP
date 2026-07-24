"""tests/e2e/test_health.py — liveness/readiness probes (Phase 1 audit,
§9 Observability). Bunlar YENİ MƏNTİQ yoxlamır — YALNIZ HTTP qatının real
DB-yə qoşula bildiyini sübut edir."""


def test_liveness_does_not_require_auth(client):
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_readiness_reports_database_ok(client):
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == "ok"


def test_every_response_carries_a_correlation_id_header(client):
    resp = client.get("/health/live")
    assert "X-Request-ID" in resp.headers
    assert resp.headers["X-Request-ID"].startswith("req_")


def test_every_response_carries_baseline_security_headers(client):
    """Staging-readiness pass tapıntısı: ƏVVƏLLƏR heç bir müdafiə-dərinliyi
    HTTP başlığı YOX idi (bax `api/middleware.py`-dəki düzəliş şərhi)."""
    resp = client.get("/health/live")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"
