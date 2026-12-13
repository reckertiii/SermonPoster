from __future__ import annotations


def test_auth_and_rbac_enforcement(app_env):
    client = app_env["client"]

    # Unauthenticated requests rejected
    assert client.get("/api/speakers").status_code == 401
    assert client.get("/api/settings").status_code == 401

    # Login as volunteer
    res = client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )
    assert res.status_code == 200
    assert res.json()["role"] == "volunteer"

    # Volunteer can read speakers, public settings, incoming files, and jobs
    assert client.get("/api/speakers").status_code == 200
    assert client.get("/api/speakers").json()[0]["name"] == "Kristy Harrison"
    assert client.get("/api/settings/public").status_code == 200
    assert client.get("/api/files/incoming").status_code == 200
    assert client.get("/api/jobs").status_code == 200

    # Volunteer is forbidden from admin endpoints
    assert client.post("/api/speakers", json={"name": "New Speaker"}).status_code == 403
    assert client.get("/api/settings").status_code == 403
    assert client.put("/api/settings", json={"church_name": "Other"}).status_code == 403
    assert (
        client.post(
            "/api/auth/password",
            json={"target_username": "admin", "new_password": "hacked123"},
        ).status_code
        == 403
    )

    # Logout and login as admin
    assert client.post("/api/auth/logout").status_code == 200
    res_admin = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    assert res_admin.status_code == 200
    assert res_admin.json()["role"] == "admin"

    # Admin can manage speakers and settings
    spk_res = client.post("/api/speakers", json={"name": "Pastor Mike"})
    assert spk_res.status_code == 201
    assert spk_res.json()["name"] == "Pastor Mike"

    put_res = client.put(
        "/api/settings",
        json={"nucleus_email": "media@gracecny.com", "nucleus_password": "secret-pw"},
    )
    assert put_res.status_code == 200
    assert put_res.json()["nucleus_email"] == "media@gracecny.com"
    assert put_res.json()["has_nucleus_password"] is True


def test_user_management_crud_and_guards(app_env):
    client = app_env["client"]

    # Volunteer cannot access /api/users
    client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )
    assert client.get("/api/users").status_code == 403
    assert (
        client.post(
            "/api/users",
            json={"username": "extra", "password": "password123", "role": "volunteer"},
        ).status_code
        == 403
    )

    # Admin login
    client.post("/api/auth/logout")
    admin_me = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    ).json()

    users_list = client.get("/api/users")
    assert users_list.status_code == 200
    assert {u["username"] for u in users_list.json()} == {"admin", "volunteer"}

    # Create a new volunteer and a second admin
    vol_res = client.post(
        "/api/users",
        json={"username": "Sarah.Media", "password": "initial-pass-1", "role": "volunteer"},
    )
    assert vol_res.status_code == 201
    vol_user = vol_res.json()
    assert vol_user["username"] == "sarah.media"
    assert vol_user["role"] == "volunteer"

    # Duplicate username rejected
    dup_res = client.post(
        "/api/users",
        json={"username": "sarah.media", "password": "another-pass", "role": "volunteer"},
    )
    assert dup_res.status_code == 409

    adm2_res = client.post(
        "/api/users",
        json={"username": "co.admin", "password": "coadmin-pass", "role": "admin"},
    )
    assert adm2_res.status_code == 201
    co_admin = adm2_res.json()

    # Self-demote and self-delete are blocked
    assert (
        client.put(f"/api/users/{admin_me['id']}", json={"role": "volunteer"}).status_code
        == 400
    )
    assert client.delete(f"/api/users/{admin_me['id']}").status_code == 400

    # Promote & reset password for sarah.media
    upd_res = client.put(
        f"/api/users/{vol_user['id']}",
        json={"role": "admin", "password": "updated-pass-2"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["role"] == "admin"

    # Delete co_admin and demote sarah.media back to volunteer
    assert client.delete(f"/api/users/{co_admin['id']}").status_code == 200
    assert (
        client.put(f"/api/users/{vol_user['id']}", json={"role": "volunteer"}).status_code
        == 200
    )

    # New user can log in with updated password
    client.post("/api/auth/logout")
    login_new = client.post(
        "/api/auth/login",
        json={"username": "sarah.media", "password": "updated-pass-2"},
    )
    assert login_new.status_code == 200
    assert login_new.json()["role"] == "volunteer"


def test_session_cookie_secure_flag_on_https(app_env):
    client = app_env["client"]

    res_http = client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
    )
    assert res_http.status_code == 200
    cookie_http = res_http.headers.get("set-cookie", "")
    assert "gcf_session=" in cookie_http
    assert "; secure" not in cookie_http.lower()

    res_https = client.post(
        "/api/auth/login",
        json={"username": "volunteer", "password": "volunteer-test-pass"},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert res_https.status_code == 200
    cookie_https = res_https.headers.get("set-cookie", "")
    assert "; secure" in cookie_https.lower()
