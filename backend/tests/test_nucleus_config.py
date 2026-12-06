from __future__ import annotations

import json

from app.services import nucleus


def test_nucleus_login_url_defaults_and_sync(app_env):
    client = app_env["client"]
    settings = app_env["settings"]

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )

    # Default nucleus_url and selector login_url use /accounts/sign-in
    res = client.get("/api/settings")
    assert res.status_code == 200
    assert res.json()["nucleus_url"] == "https://app.nucleus.church/accounts/sign-in"

    sel = nucleus.load_nucleus_selectors(settings)
    assert sel["login_url"] == "https://app.nucleus.church/accounts/sign-in"
    assert nucleus._resolve_login_url(sel, settings) == "https://app.nucleus.church/accounts/sign-in"

    # Updating nucleus_url in Admin Settings updates both DB and nucleus_selectors.json
    custom_url = "https://app.nucleus.church/custom/sign-in"
    put_res = client.put("/api/settings", json={"nucleus_url": custom_url})
    assert put_res.status_code == 200
    assert put_res.json()["nucleus_url"] == custom_url

    updated_sel = nucleus.load_nucleus_selectors(settings)
    assert updated_sel["login_url"] == custom_url
    assert nucleus._resolve_login_url(updated_sel, settings) == custom_url


def test_nucleus_legacy_login_url_migrated(app_env):
    settings = app_env["settings"]
    settings.nucleus_selectors_path.write_text(
        json.dumps({"login_url": "https://app.nucleus.church/login"}),
        encoding="utf-8",
    )

    loaded = nucleus.load_nucleus_selectors(settings)
    assert loaded["login_url"] == "https://app.nucleus.church/accounts/sign-in"
    assert nucleus._resolve_login_url(loaded, settings) == "https://app.nucleus.church/accounts/sign-in"
