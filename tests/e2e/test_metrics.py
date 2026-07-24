"""tests/e2e/test_metrics.py — Prometheus scrape endpoint (Phase 12,
production-hardening pass)."""


def test_metrics_endpoint_does_not_require_auth(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]


def test_metrics_reflect_real_http_traffic(client):
    client.get("/health/live")
    client.get("/health/live")
    resp = client.get("/metrics")
    body = resp.text
    assert "radar_http_requests_total" in body
    assert 'path="/health/live"' in body


def test_metrics_route_label_uses_template_not_raw_path(client, superadmin_token):
    """Kardinallıq partlaması qorunması: `/violations/{id}` LABEL olaraq
    ŞABLON kimi görünməlidir, hər fərqli ID ÜÇÜN AYRI label YOX. (Label
    dəyəri router-in ÖZ `.path`-idir — `/api/v1` mount prefiksi daxil deyil,
    bu, FastAPI-nin `APIRoute.path`-inin necə işlədiyinin təbii nəticəsidir,
    kardinallıq qarantiyasını POZMUR.)"""
    headers = {"Authorization": f"Bearer {superadmin_token}"}
    client.get("/api/v1/violations/1", headers=headers)
    client.get("/api/v1/violations/2", headers=headers)
    resp = client.get("/metrics")
    body = resp.text
    assert 'path="/violations/{violation_id}"' in body
    assert "/violations/1" not in body
    assert "/violations/2" not in body
