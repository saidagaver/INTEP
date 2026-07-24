"""tests/e2e/test_error_handling.py — staging-readiness pass (Phase 5,
failure/resilience validation): malformed/invalid requests must fail
safely with a structured error envelope, never a raw stack trace or a
server crash."""


def test_malformed_json_body_returns_structured_422(client):
    resp = client.post("/api/v1/auth/login", content=b'{not valid json',
                        headers={"content-type": "application/json"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["error_code"] == "REQUEST_VALIDATION_ERROR"
    assert "request_id" in body


def test_missing_required_field_returns_structured_422(client):
    resp = client.post("/api/v1/auth/login", json={"username": "x"})
    assert resp.status_code == 422
    assert resp.json()["error"]["error_code"] == "REQUEST_VALIDATION_ERROR"


def test_wrong_field_type_returns_structured_422(client):
    resp = client.post("/api/v1/auth/login", json={"username": "x", "password": 12345})
    assert resp.status_code == 422
    assert resp.json()["error"]["error_code"] == "REQUEST_VALIDATION_ERROR"


def test_unknown_route_returns_404_not_a_crash(client):
    resp = client.get("/api/v1/this-route-does-not-exist")
    assert resp.status_code == 404


def test_wrong_http_method_returns_405_not_a_crash(client):
    resp = client.get("/api/v1/auth/login")  # login is POST-only
    assert resp.status_code == 405
