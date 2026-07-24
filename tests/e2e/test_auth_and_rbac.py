"""tests/e2e/test_auth_and_rbac.py — login/refresh/logout HTTP axını
VƏ mövcud RBAC-ın (`CAN_VIEW_SECURITY_DASHBOARD`) HTTP sərhədində DƏ tətbiq
olunduğunun sübutu (bax `security_monitoring_service.get_dashboard()`,
Phase 1 audit tapıntısı — bu icazə yoxlaması artıq servis qatında var,
BURADA YENİDƏN YAZILMIR, YALNIZ HTTP-yə keçdiyi TƏSDİQLƏNİR)."""


def test_login_with_valid_credentials_returns_tokens(client, superadmin_token):
    assert superadmin_token  # fixture özü login edir və token qaytarır


def test_login_with_wrong_password_returns_401_structured_error(client):
    client.app.state.container.authorization_service.seed_defaults()
    client.app.state.container.authentication_service.create_admin(
        None, "wrong.pw.user", "Str0ng!Passw0rd#2026", role="SuperAdmin"
    )
    resp = client.post("/api/v1/auth/login", json={"username": "wrong.pw.user", "password": "yanlis-parol"})
    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["error_code"] == "INVALID_CREDENTIALS"
    assert "request_id" in body


def test_protected_endpoint_without_token_returns_401(client):
    resp = client.get("/api/v1/security/dashboard")
    assert resp.status_code == 401
    assert resp.json()["error"]["error_code"] == "INVALID_SESSION"


def test_protected_endpoint_with_garbage_token_returns_401(client):
    resp = client.get("/api/v1/security/dashboard", headers={"Authorization": "Bearer not-a-real-token"})
    assert resp.status_code == 401


def test_readonly_role_is_denied_security_dashboard(client, readonly_token):
    resp = client.get("/api/v1/security/dashboard", headers={"Authorization": f"Bearer {readonly_token}"})
    assert resp.status_code == 403
    assert resp.json()["error"]["error_code"] == "PERMISSION_DENIED"


def test_superadmin_can_view_security_dashboard(client, superadmin_token):
    resp = client.get("/api/v1/security/dashboard", headers={"Authorization": f"Bearer {superadmin_token}"})
    assert resp.status_code == 200
    assert "disk_used_percent" in resp.json()


def test_logout_revokes_the_session(client, superadmin_token):
    resp = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {superadmin_token}"})
    assert resp.status_code == 204

    # EYNİ token artıq İŞLƏMİR (sessiya ləğv edilib).
    resp = client.get("/api/v1/security/dashboard", headers={"Authorization": f"Bearer {superadmin_token}"})
    assert resp.status_code == 401


def test_refresh_token_issues_a_new_working_access_token(client):
    container = client.app.state.container
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(None, "refresh.user", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    login_resp = client.post("/api/v1/auth/login",
                              json={"username": "refresh.user", "password": "Str0ng!Passw0rd#2026"})
    refresh_token = login_resp.json()["refresh_token"]

    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    new_token = resp.json()["access_token"]

    resp = client.get("/api/v1/security/dashboard", headers={"Authorization": f"Bearer {new_token}"})
    assert resp.status_code == 200
