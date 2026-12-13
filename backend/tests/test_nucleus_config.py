from __future__ import annotations

import json

from urllib.parse import parse_qs, urlparse

from app.database import init_db, set_setting
from app.services import nucleus
from app.services import youtube as youtube_service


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


def test_db_legacy_nucleus_url_migrated(app_env):
    settings = app_env["settings"]
    set_setting("nucleus_url", "https://app.nucleus.church/login", is_encrypted=False, settings=settings)
    init_db(settings)

    sel = nucleus.load_nucleus_selectors(settings)
    assert nucleus._resolve_login_url(sel, settings) == "https://app.nucleus.church/accounts/sign-in"


def test_youtube_oauth_callback_state_validation(app_env, monkeypatch):
    client = app_env["client"]
    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    client.put(
        "/api/settings",
        json={"youtube_client_id": "test-client-id", "youtube_client_secret": "test-client-secret"},
    )

    auth_res = client.get("/api/youtube/auth-url")
    assert auth_res.status_code == 200
    auth_url = auth_res.json()["auth_url"]
    state_param = parse_qs(urlparse(auth_url).query)["state"][0]

    # Missing or tampered state must be rejected
    assert client.get("/api/youtube/callback?code=fake-code").status_code == 400
    assert (
        client.get("/api/youtube/callback?code=fake-code&state=tampered.token").status_code
        == 400
    )

    captured = {}

    def fake_exchange(code, redirect_uri=None, request_base_url="", settings=None):
        captured["code"] = code
        captured["redirect_uri"] = redirect_uri

    monkeypatch.setattr(youtube_service, "exchange_code_for_token", fake_exchange)

    ok_res = client.get(f"/api/youtube/callback?code=good-code&state={state_param}")
    assert ok_res.status_code == 200
    assert captured["code"] == "good-code"
    assert captured["redirect_uri"] == auth_res.json()["redirect_uri"]


def test_nucleus_default_settings_roundtrip(app_env):
    client = app_env["client"]
    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )

    pub_before = client.get("/api/settings/public").json()
    assert pub_before["nucleus_default_privacy"] == "public"
    assert pub_before["nucleus_default_service_time"] == "09:00"
    assert pub_before["nucleus_default_bible_version"] == "NIV"
    assert pub_before["nucleus_default_playlist_position"] == "Add to Bottom"
    assert pub_before["nucleus_include_in_podcast_default"] is True

    put_res = client.put(
        "/api/settings",
        json={
            "nucleus_default_privacy": "hidden",
            "nucleus_default_service_time": "10:30",
            "nucleus_default_bible_version": "ESV",
            "nucleus_default_playlist_position": "Add to Top",
            "nucleus_include_in_podcast_default": False,
        },
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["nucleus_default_privacy"] == "hidden"
    assert body["nucleus_default_service_time"] == "10:30"
    assert body["nucleus_default_bible_version"] == "ESV"
    assert body["nucleus_default_playlist_position"] == "Add to Top"
    assert body["nucleus_include_in_podcast_default"] is False

    pub_after = client.get("/api/settings/public").json()
    assert pub_after["nucleus_default_privacy"] == "hidden"
    assert pub_after["nucleus_default_service_time"] == "10:30"
    assert pub_after["nucleus_default_bible_version"] == "ESV"
    assert pub_after["nucleus_default_playlist_position"] == "Add to Top"
    assert pub_after["nucleus_include_in_podcast_default"] is False


def test_nucleus_speaker_resolution_and_verse_normalization():
    speakers = [
        {"name": "Kristy Harrison", "title": "Pastor", "is_guest": False},
        {"name": "Katie Stevens", "title": "", "is_guest": True},
    ]
    assert nucleus._resolve_speaker_list({"speakers": speakers}) == [
        "Kristy Harrison",
        "Katie Stevens",
    ]
    assert nucleus._resolve_speaker_list({"speaker_name": "John Doe, Jane Doe"}) == [
        "John Doe",
        "Jane Doe",
    ]
    assert nucleus._normalize_verse_for_input("7-10", "number") == "7"
    assert nucleus._normalize_verse_for_input("7-10", "text") == "7-10"
    assert nucleus._normalize_verse_for_input("abc", "number") == ""


def test_youtube_oauth_pkce_verifier_persisted_and_full_url_pasted(app_env, monkeypatch):
    import base64
    import hashlib
    from types import SimpleNamespace
    from app.database import get_setting

    client = app_env["client"]
    settings = app_env["settings"]

    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )
    client.put(
        "/api/settings",
        json={"youtube_client_id": "test-client-id", "youtube_client_secret": "test-client-secret"},
    )

    auth_res = client.get("/api/youtube/auth-url?redirect_uri=http://localhost")
    assert auth_res.status_code == 200
    auth_url = auth_res.json()["auth_url"]
    qs = parse_qs(urlparse(auth_url).query)
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["prompt"] == ["select_account consent"]

    pending = json.loads(get_setting("youtube_pending_oauth_json", settings))
    verifier = pending["code_verifier"]
    expected_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert qs["code_challenge"] == [expected_challenge]
    assert pending["redirect_uri"] == "http://localhost"

    recorded: dict = {}

    class FakeFlow:
        def __init__(self, redirect_uri, code_verifier):
            recorded["flow_redirect_uri"] = redirect_uri
            recorded["flow_code_verifier"] = code_verifier
            self.credentials = SimpleNamespace(to_json=lambda: '{"token":"ok"}')

        def fetch_token(self, **kwargs):
            recorded["fetch_kwargs"] = kwargs

    def fake_from_client_config(client_config, scopes, **kwargs):
        return FakeFlow(kwargs.get("redirect_uri"), kwargs.get("code_verifier"))

    monkeypatch.setattr(youtube_service.Flow, "from_client_config", fake_from_client_config)

    state_param = qs["state"][0]
    pasted_url = (
        f"http://localhost/?state={state_param}&iss=https://accounts.google.com"
        "&code=4%2F0TestCode&scope=https://www.googleapis.com/auth/youtube"
    )
    ex_res = client.post("/api/youtube/exchange-code", json={"code": pasted_url})
    assert ex_res.status_code == 200
    assert ex_res.json()["connected"] is True

    assert recorded["flow_redirect_uri"] == "http://localhost"
    assert recorded["flow_code_verifier"] == verifier
    assert recorded["fetch_kwargs"]["code"] == "4/0TestCode"
    assert recorded["fetch_kwargs"]["code_verifier"] == verifier
    assert get_setting("youtube_token_json", settings) == '{"token":"ok"}'
    assert get_setting("youtube_pending_oauth_json", settings) == ""


def test_youtube_oauth_private_lan_ip_defaults_to_localhost(app_env):
    settings = app_env["settings"]
    assert (
        youtube_service._default_redirect_uri("http://192.168.32.104:9081/", settings)
        == "http://localhost"
    )
    assert (
        youtube_service._default_redirect_uri("http://127.0.0.1:8080/", settings)
        == "http://127.0.0.1:8080/api/youtube/callback"
    )
    assert (
        youtube_service._default_redirect_uri("https://sermons.gracecny.com/", settings)
        == "https://sermons.gracecny.com/api/youtube/callback"
    )
