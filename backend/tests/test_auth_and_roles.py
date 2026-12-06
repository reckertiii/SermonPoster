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
