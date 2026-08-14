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
    ŞABLON kimi görünməlidir, hər fərqli ID ÜÇÜN AYRI label YOX. Label dəyəri
    router-in ÖZ `.path`-idir — bunun `/api/v1` mount prefiksini daxil edib
    etməməsi Starlette versiyasından asılıdır (0.49.x prefiksi daxil edir,
    1.x etmir — `APIRoute.path`-in necə işlədiyinin dəyişən təbii
    nəticəsidir), ona görə HƏR İKİ formanı qəbul edirik; qarantiya olunan
    YEGANƏ şey RAW ID-nin heç vaxt ayrı label kimi görünməməsidir."""
    headers = {"Authorization": f"Bearer {superadmin_token}"}
    client.get("/api/v1/violations/1", headers=headers)
    client.get("/api/v1/violations/2", headers=headers)
    resp = client.get("/metrics")
    body = resp.text
    assert (
        'path="/violations/{violation_id}"' in body
        or 'path="/api/v1/violations/{violation_id}"' in body
    )
    assert "/violations/1" not in body
    assert "/violations/2" not in body
