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


async def test_nucleus_login_switches_from_signup_and_handles_two_step(app_env):
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    settings = app_env["settings"]
    events: list[tuple[str, str]] = []

    class FakeLocator:
        def __init__(self, fake_page, matcher, excludes_nucleus_1=False):
            self._page = fake_page
            self._matcher = matcher
            self._excludes_n1 = excludes_nucleus_1

        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        def filter(self, has_not_text=None, **_kwargs):
            return FakeLocator(self._page, self._matcher, excludes_nucleus_1=bool(has_not_text))

        def _is_visible(self) -> bool:
            st = self._page.stage
            m = self._matcher.lower()
            if "already have an account" in m or "let'?s sign up" in m:
                return st == "signup"
            if ("sign in" in m or "log in" in m) and "submit" not in m:
                return st in ("signup", "password")
            if "sign in" in m or "log in" in m:
                return st in ("signup", "password")
            if 'type="email"' in m or 'name="email"' in m or "email" in m:
                return st in ("signup", "email")
            if 'type="password"' in m or 'name="password"' in m or "password" in m:
                return st == "password"
            if "continue" in m or "submit" in m:
                return st == "email"
            return False

        async def wait_for(self, state="visible", timeout=0):
            if not self._is_visible():
                raise PlaywrightTimeoutError(f"Not visible in stage {self._page.stage}: {self._matcher}")

        async def fill(self, value: str):
            events.append(("fill", f"{self._page.stage}:{value}"))

        async def press(self, key: str):
            events.append(("press", f"{self._page.stage}:{key}"))

        async def click(self, **_kwargs):
            events.append(("click", f"{self._page.stage}:{self._matcher}"))
            if self._page.stage == "signup":
                self._page.stage = "email"
                self._page.url = "https://app.nucleus.church/accounts/sign-in"
            elif self._page.stage == "email":
                self._page.stage = "password"
            elif self._page.stage == "password":
                self._page.stage = "dashboard"
                self._page.url = "https://app.nucleus.church/c/3421bec5/sermons/sermons"

    class FakePage:
        def __init__(self):
            self.stage = "signup"
            self.url = "https://app.nucleus.church/accounts/sign-up"

        async def goto(self, url, wait_until="domcontentloaded", timeout=10000):
            events.append(("goto", url))

        async def wait_for_timeout(self, ms):
            return None

        def get_by_text(self, pattern, exact=False):
            text = pattern.pattern if hasattr(pattern, "pattern") else str(pattern)
            return FakeLocator(self, text)

        def locator(self, selector: str):
            return FakeLocator(self, selector)

    selectors = dict(nucleus.DEFAULT_NUCLEUS_SELECTORS)
    selectors["post_login_wait_ms"] = 0
    fake_page = FakePage()

    await nucleus._login_nucleus(
        fake_page,
        selectors,
        "mharrison@gcfcortland.org",
        "secret-pass",
        5000,
        settings,
    )

    assert fake_page.stage == "dashboard"
    assert fake_page.url == "https://app.nucleus.church/c/3421bec5/sermons/sermons"
    assert events[1][0] == "click"  # switched off signup first
    assert ("fill", "email:mharrison@gcfcortland.org") in events
    assert ("fill", "password:secret-pass") in events


async def test_nucleus_react_select_speaker_focuses_without_unforced_click():
    events: list[tuple[str, str]] = []
    typed: list[str] = []

    class ComboboxLocator:
        def __init__(self, kind: str, pattern: str = ""):
            self.kind = kind
            self.pattern = pattern

        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        def filter(self, **_kwargs):
            return self

        async def wait_for(self, state="visible", timeout=0):
            return None

        async def click(self, timeout=0, force=False):
            if self.kind == "combobox" and not force:
                raise AssertionError("placeholder div intercepts pointer events on unforced click")
            events.append(("click", f"{self.kind}:force={force}"))

        async def focus(self):
            events.append(("focus", self.kind))

        async def fill(self, val: str, force=False):
            if self.kind == "combobox" and not force:
                raise AssertionError("fill without force should not be needed on combobox")
            events.append(("fill", f"{self.kind}:{val}:force={force}"))

    class FakeKeyboard:
        async def type(self, text: str, delay=0):
            typed.append(text)

        async def press(self, key: str):
            events.append(("press", key))

    class FakePage:
        def __init__(self):
            self.keyboard = FakeKeyboard()

        async def wait_for_timeout(self, ms):
            return None

        def get_by_text(self, text, exact=False):
            return ComboboxLocator("text", str(text))

        def locator(self, selector: str):
            sel = selector.lower()
            if '[role="option"]' in sel or "option" in sel:
                return ComboboxLocator("option", selector)
            if "placeholder" in sel and "speaker" in sel and "combobox" not in sel:
                return ComboboxLocator("trigger", selector)
            return ComboboxLocator("combobox", selector)

    selectors = {
        "speaker_trigger": 'input[placeholder*="Choose existing speaker" i]',
        "speaker_search_input": 'input[role="combobox"]',
    }
    logs: list[str] = []
    await nucleus._fill_nucleus_speakers(
        FakePage(),
        ["Kristy Harrison", "Katie Stevens"],
        selectors,
        5000,
        logs.append,
    )

    assert typed == ["Kristy Harrison", "Katie Stevens"]
    assert ("focus", "combobox") in events
    assert ("click", "option:force=True") in events


async def test_nucleus_finish_remaining_setup_steps_advances_to_editor():
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    clicked: list[str] = []

    class SetupLocator:
        def __init__(self, fake_page, kind: str, selector: str):
            self._page = fake_page
            self._kind = kind
            self._selector = selector

        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        async def is_visible(self) -> bool:
            return self._kind == "heading" and self._page.step < 2

        async def inner_text(self) -> str:
            return "Final Setup" if self._page.step == 0 else "One Last Step"

        async def scroll_into_view_if_needed(self):
            return None

        async def wait_for(self, state="visible", timeout=0):
            if self._kind == "media":
                if self._page.step >= 2:
                    return None
                raise PlaywrightTimeoutError("still in setup")
            if self._kind == "action":
                sel = self._selector.lower()
                if self._page.step == 0 and '"continue"' in sel:
                    return None
                if self._page.step == 1 and '"finish"' in sel:
                    return None
                raise PlaywrightTimeoutError("not matching current action")
            raise PlaywrightTimeoutError("hidden")

        async def click(self, force=False):
            clicked.append(f"{self._page.step}:{self._selector}:force={force}")
            self._page.step += 1
            if self._page.step >= 2:
                self._page.url = "https://app.nucleus.church/c/3421bec5/sermons/sermons/sermon_123"

    class SetupPage:
        def __init__(self):
            self.step = 0
            self.url = "https://app.nucleus.church/c/3421bec5/sermons/sermons/sermon_123/setup"

        async def wait_for_timeout(self, ms):
            return None

        def get_by_text(self, text, exact=False):
            return SetupLocator(self, "media", str(text))

        def locator(self, selector: str):
            if selector == "h1, h2":
                return SetupLocator(self, "heading", selector)
            return SetupLocator(self, "action", selector)

    fake_page = SetupPage()
    logs: list[str] = []
    await nucleus._finish_remaining_setup_steps(
        fake_page, dict(nucleus.DEFAULT_NUCLEUS_SELECTORS), 5000, logs.append
    )
    assert fake_page.step == 2
    assert "/setup" not in fake_page.url
    assert len(clicked) == 2

    # Already on editor -> returns immediately with no extra clicks
    await nucleus._finish_remaining_setup_steps(
        fake_page, dict(nucleus.DEFAULT_NUCLEUS_SELECTORS), 5000, logs.append
    )
    assert len(clicked) == 2


async def test_nucleus_fill_scripture_rows_clicks_add_another_and_focuses_open_combobox():
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    version_options = [
        "NIRV: New International Reader's Version",
        "NIV: New International Version",
        "NIVUK: New International Version - UK",
        "NLT: New Living Translation",
        "ESV: English Standard Version",
    ]
    book_options = ["James", "John", "1 John"]

    class ScriptureState:
        def __init__(self):
            self.rows: list[dict[str, str]] = []
            self.add_clicks = 0
            self.open_field: tuple[int, str] | None = None
            self.focused_history: list[tuple[int, str]] = []
            self.active_field: tuple[int, str] | None = None
            self.typed_filter = ""
            self.pressed_keys: list[tuple[str, str]] = []
            self.scroll_calls = 0

    class FakeScriptureElement:
        def __init__(self, state: ScriptureState, kind: str, payload=None):
            self.state = state
            self.kind = kind
            self.payload = payload

        @property
        def first(self):
            return FakeScriptureElement(self.state, self.kind, self._resolve_index(0))

        @property
        def last(self):
            return FakeScriptureElement(self.state, self.kind, self._resolve_index(-1))

        def _resolve_index(self, pos: int):
            if self.kind == "card_chain":
                has_scripture, has_add, excludes_media = self.payload
                return (has_scripture, has_add, excludes_media, pos)
            if self.kind == "num_inputs_group":
                items = [
                    (idx, col)
                    for idx in range(len(self.state.rows))
                    for col in ("chapter", "verse")
                ]
                return items[pos] if items else None
            if self.kind == "trigger_query":
                field = self.payload
                key = f"{field}_label"
                matches = [
                    idx
                    for idx, row in enumerate(self.state.rows)
                    if (
                        "Choose version"
                        if field == "version"
                        else "Choose book"
                    )
                    in row[key]
                ]
                if not matches:
                    matches = list(range(len(self.state.rows)))
                return (field, matches[pos]) if matches else None
            if self.kind == "option_list":
                vals = self.payload or []
                return vals[pos] if vals else None
            return self.payload

        def nth(self, index: int):
            if self.kind == "num_inputs_group":
                items = [
                    (idx, col)
                    for idx in range(len(self.state.rows))
                    for col in ("chapter", "verse")
                ]
                return FakeScriptureElement(self.state, "num_input", items[index])
            return self

        def filter(self, has=None, has_not=None, has_text=None, **_kwargs):
            if self.kind == "card_chain":
                has_scripture, has_add, excludes_media = self.payload
                if isinstance(has, FakeScriptureElement):
                    if has.kind == "marker_scripture":
                        has_scripture = True
                    elif has.kind == "marker_add_another":
                        has_add = True
                if isinstance(has_not, FakeScriptureElement) and has_not.kind == "marker_media":
                    excludes_media = True
                return FakeScriptureElement(
                    self.state, "card_chain", (has_scripture, has_add, excludes_media)
                )
            if self.kind == "option_list":
                opts = list(self.payload or [])
                if isinstance(has_text, str):
                    opts = [o for o in opts if has_text.lower() in o.lower()]
                elif hasattr(has_text, "search"):
                    opts = [o for o in opts if has_text.search(o)]
                return FakeScriptureElement(self.state, "option_list", opts)
            return self

        def locator(self, selector: str):
            sel = selector.lower()
            if self.kind == "card_chain":
                has_scripture, has_add, excludes_media, pos = self.payload
                if has_scripture and (not has_add or not excludes_media) and pos == -1:
                    return FakeScriptureElement(self.state, "header_only", selector)
                if "add another" in sel:
                    return FakeScriptureElement(self.state, "add_another_btn")
                if "choose version" in sel:
                    return FakeScriptureElement(self.state, "trigger_query", "version")
                if "choose book" in sel:
                    return FakeScriptureElement(self.state, "trigger_query", "book")
                if 'aria-expanded="true"' in sel:
                    return FakeScriptureElement(self.state, "open_combobox")
                if 'role="combobox"' in sel and 'not([role="combobox"])' not in sel:
                    return FakeScriptureElement(self.state, "any_combobox")
                if 'not([role="combobox"])' in sel:
                    return FakeScriptureElement(self.state, "num_inputs_group")
            if self.kind == "menu_scope":
                opts = self._current_filtered_options()
                return FakeScriptureElement(self.state, "option_list", opts)
            return self.page_locator_fallback(selector)

        def page_locator_fallback(self, selector: str):
            sel = selector.lower()
            if 'placeholder*="search"' in sel or 'type="search"' in sel:
                return FakeScriptureElement(self.state, "missing")
            if '[role="listbox"]' in sel and 'aria-expanded="true"' in sel:
                return FakeScriptureElement(self.state, "open_combobox")
            if '[role="listbox"]' in sel and '[role="option"]' not in sel:
                return FakeScriptureElement(self.state, "menu_scope")
            if 'aria-expanded="true"' in sel:
                return FakeScriptureElement(self.state, "open_combobox")
            if 'role="option"' in sel or "option" in sel:
                opts = self._current_filtered_options()
                return FakeScriptureElement(self.state, "option_list", opts)
            return FakeScriptureElement(self.state, "missing")

        def get_by_text(self, text, exact=False):
            s = str(text)
            if "Add Another" in s:
                return FakeScriptureElement(self.state, "add_another_btn")
            if "Choose version" in s:
                return FakeScriptureElement(self.state, "trigger_query", "version")
            if "Choose book" in s:
                return FakeScriptureElement(self.state, "trigger_query", "book")
            if self.kind == "menu_scope":
                opts = self._current_filtered_options()
                matched = [o for o in opts if (o == s if exact else s.lower() in o.lower())]
                return FakeScriptureElement(self.state, "option_list", matched)
            return FakeScriptureElement(self.state, "missing")

        def _current_filtered_options(self) -> list[str]:
            if not self.state.open_field:
                return []
            _, field = self.state.open_field
            pool = version_options if field == "version" else book_options
            q = self.state.typed_filter.lower().strip()
            return [o for o in pool if not q or q in o.lower()]

        async def scroll_into_view_if_needed(self):
            self.state.scroll_calls += 1

        async def count(self) -> int:
            if self.kind == "num_inputs_group":
                return len(self.state.rows) * 2
            return 0

        async def wait_for(self, state="visible", timeout=0):
            if self.kind in ("missing", "header_only"):
                raise PlaywrightTimeoutError("element not present")
            if self.kind == "card_chain":
                has_scripture, has_add, excludes_media, _ = self.payload
                if has_scripture and has_add and excludes_media:
                    return None
                raise PlaywrightTimeoutError("card missing")
            if self.kind == "open_combobox":
                if self.state.open_field is not None:
                    return None
                raise PlaywrightTimeoutError("no expanded combobox")
            if self.kind == "any_combobox":
                raise AssertionError(
                    "_select_dropdown_option must not focus unexpanded [role=combobox]"
                )
            if self.kind == "trigger_query":
                if not isinstance(self.payload, tuple):
                    raise PlaywrightTimeoutError("no matching trigger")
                return None
            if self.kind == "option_list":
                if not self.payload:
                    raise PlaywrightTimeoutError("no matching option")
                return None
            return None

        async def click(self, timeout=0, force=False):
            if self.kind == "add_another_btn":
                self.state.add_clicks += 1
                self.state.rows.append(
                    {
                        "version_label": "Choose version...",
                        "book_label": "Choose book...",
                        "version": "",
                        "book": "",
                        "chapter": "",
                        "verse": "",
                    }
                )
                return None
            if self.kind == "trigger_query":
                field, row_idx = self.payload
                self.state.open_field = (row_idx, field)
                self.state.active_field = (row_idx, field)
                self.state.typed_filter = ""
                return None
            if self.kind == "option_list":
                chosen = self.payload
                assert self.state.open_field is not None
                row_idx, field = self.state.open_field
                self.state.rows[row_idx][field] = chosen
                self.state.rows[row_idx][f"{field}_label"] = chosen
                self.state.open_field = None
                return None
            if self.kind == "num_input":
                self.state.active_field = self.payload
                return None
            raise PlaywrightTimeoutError(f"cannot click {self.kind}")

        async def focus(self):
            if self.kind == "any_combobox":
                raise AssertionError("Must not steal focus to unexpanded BOOK combobox!")
            if self.kind == "open_combobox":
                assert self.state.open_field is not None
                self.state.active_field = self.state.open_field
                self.state.focused_history.append(self.state.open_field)

        async def fill(self, value: str, force=False):
            if self.kind == "open_combobox":
                self.state.typed_filter = value
                return None
            if self.kind == "num_input":
                row_idx, col = self.payload
                self.state.rows[row_idx][col] = value
                return None

        async def get_attribute(self, name: str) -> str:
            if name == "type" and self.kind == "num_input":
                return "number"
            return ""

        async def press(self, key: str):
            if self.kind == "num_input":
                row_idx, col = self.payload
                self.state.pressed_keys.append((f"{row_idx}:{col}", key))

    class FakeKeyboard:
        def __init__(self, state: ScriptureState):
            self.state = state

        async def type(self, text: str, delay=0):
            assert self.state.open_field is not None
            assert self.state.active_field == self.state.open_field
            self.state.typed_filter += text

    class FakeScripturePage:
        def __init__(self):
            self.state = ScriptureState()
            self.keyboard = FakeKeyboard(self.state)

        async def wait_for_timeout(self, ms):
            return None

        def get_by_text(self, text, exact=False):
            s = str(text)
            if s == "Scripture":
                return FakeScriptureElement(self.state, "marker_scripture")
            if "Add Another" in s:
                return FakeScriptureElement(self.state, "marker_add_another")
            if "Media Sources" in s:
                return FakeScriptureElement(self.state, "marker_media")
            return FakeScriptureElement(self.state, "missing")

        def locator(self, selector: str):
            if selector == "section, div":
                return FakeScriptureElement(self.state, "card_chain", (False, False, False))
            return FakeScriptureElement(self.state, "page").page_locator_fallback(selector)

    fake_page = FakeScripturePage()
    logs: list[str] = []
    await nucleus._fill_scripture_rows(
        fake_page,
        [
            {"version": "NLT", "book": "James", "chapter": "5", "verse": "7-12"},
            {"version": "ESV", "book": "John", "chapter": "3", "verse": "16"},
        ],
        logs.append,
    )

    assert fake_page.state.add_clicks == 2
    assert fake_page.state.focused_history == [
        (0, "version"),
        (0, "book"),
        (1, "version"),
        (1, "book"),
    ]
    assert len(fake_page.state.rows) == 2
    assert fake_page.state.rows[0] == {
        "version_label": "NLT: New Living Translation",
        "book_label": "James",
        "version": "NLT: New Living Translation",
        "book": "James",
        "chapter": "5",
        "verse": "7",
    }
    assert fake_page.state.rows[1] == {
        "version_label": "ESV: English Standard Version",
        "book_label": "John",
        "version": "ESV: English Standard Version",
        "book": "John",
        "chapter": "3",
        "verse": "16",
    }
    assert ("0:chapter", "Tab") in fake_page.state.pressed_keys
    assert ("1:verse", "Tab") in fake_page.state.pressed_keys
    assert any("clicked '+ Add Another'" in msg for msg in logs)
    assert any("Scripture #1 filled -> version_ok=True, book_ok=True" in msg for msg in logs)
    assert any("Scripture #2 filled -> version_ok=True, book_ok=True" in msg for msg in logs)
    assert not any("Could not" in msg or "skipping" in msg for msg in logs)


async def test_nucleus_dropdown_does_not_click_unrelated_page_text():
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    unrelated_clicks: list[str] = []

    class ClosedMenuLocator:
        def __init__(self, kind: str, selector: str = ""):
            self.kind = kind
            self.selector = selector

        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        def filter(self, **_kwargs):
            return self

        def locator(self, selector: str):
            return ClosedMenuLocator("missing", selector)

        def get_by_text(self, text, exact=False):
            if self.kind == "page" and str(text) == "James":
                return ClosedMenuLocator("unrelated_page_text", str(text))
            return ClosedMenuLocator("missing", str(text))

        async def scroll_into_view_if_needed(self):
            return None

        async def wait_for(self, state="visible", timeout=0):
            if self.kind in ("trigger", "unrelated_page_text"):
                return None
            raise PlaywrightTimeoutError(f"closed/missing: {self.selector}")

        async def click(self, timeout=0, force=False):
            if self.kind == "unrelated_page_text":
                unrelated_clicks.append(self.selector)
                raise AssertionError("Dropdown helper clicked unrelated text outside menu!")

    class FakeContainer:
        def locator(self, selector: str):
            if "choose book" in selector.lower():
                return ClosedMenuLocator("trigger", selector)
            return ClosedMenuLocator("missing", selector)

    class FakeKeyboard:
        async def type(self, text: str, delay=0):
            return None

    class ClosedMenuPage:
        def __init__(self):
            self.keyboard = FakeKeyboard()

        async def wait_for_timeout(self, ms):
            return None

        def locator(self, selector: str):
            return ClosedMenuLocator("missing", selector)

        def get_by_text(self, text, exact=False):
            return ClosedMenuLocator("page").get_by_text(text, exact=exact)

    ok = await nucleus._select_dropdown_option(
        ClosedMenuPage(),
        FakeContainer(),
        "Choose book",
        "James",
        match_prefix_colon=False,
    )
    assert ok is False
    assert unrelated_clicks == []


def test_nucleus_screen_classifier_and_summary():
    cases = [
        (
            {
                "url": "https://app.nucleus.church/accounts/sign-up",
                "headings": ["Let's sign up!"],
                "buttons": [{"text": "Sign In", "disabled": False}],
                "inputs": [{"tag": "input", "type": "email", "placeholder": "Email"}],
                "alerts": [],
                "body_snippet": "Already have an account? Sign In",
            },
            "signup",
        ),
        (
            {
                "url": "https://app.nucleus.church/accounts/sign-in",
                "headings": ["Sign in"],
                "buttons": [{"text": "Continue", "disabled": False}],
                "inputs": [{"tag": "input", "type": "password", "placeholder": "Password"}],
                "alerts": [],
                "body_snippet": "Enter your password",
            },
            "login",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/new",
                "headings": ["What is this sermon called?"],
                "buttons": [{"text": "Continue", "disabled": True}],
                "inputs": [{"tag": "input", "type": "text", "placeholder": "Sermon title"}],
                "alerts": [],
                "body_snippet": "Give your sermon a title",
            },
            "title",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/new",
                "headings": ["Add a brief description"],
                "buttons": [{"text": "Continue", "disabled": False}],
                "inputs": [{"tag": "textarea", "type": "", "placeholder": "Description"}],
                "alerts": [],
                "body_snippet": "Add a brief description",
            },
            "description",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/new",
                "headings": ["Who's speaking?"],
                "buttons": [{"text": "Continue", "disabled": False}],
                "inputs": [{"tag": "input", "type": "text", "placeholder": "Choose existing speaker..."}],
                "alerts": [],
                "body_snippet": "Who's speaking?",
            },
            "speakers",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/new",
                "headings": ["Now, add the date & time"],
                "buttons": [{"text": "Create Sermon", "disabled": False}],
                "inputs": [{"tag": "input", "type": "text", "placeholder": "mm/dd/yyyy"}],
                "alerts": [],
                "body_snippet": "Create Sermon",
            },
            "date_time",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1/setup",
                "headings": ["Choose this sermon's privacy"],
                "buttons": [{"text": "Continue", "disabled": False}],
                "inputs": [],
                "alerts": [],
                "body_snippet": "Public Hidden Private",
            },
            "privacy",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1/setup",
                "headings": ["Need to add it to a playlist?"],
                "buttons": [{"text": "Continue", "disabled": True}],
                "inputs": [{"tag": "input", "role": "combobox", "placeholder": "Choose playlist"}],
                "alerts": [],
                "body_snippet": "Yes, add it to a playlist",
            },
            "playlist",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1",
                "headings": ["Sermon Info & Media", "Media Sources"],
                "buttons": [{"text": "Publish", "disabled": False}],
                "inputs": [],
                "alerts": [],
                "body_snippet": "Media Sources Scripture Topics",
            },
            "editor",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1/publish",
                "headings": ["Ready to publish this sermon?"],
                "buttons": [{"text": "Yes! Publish now", "disabled": False}],
                "inputs": [],
                "alerts": [],
                "body_snippet": "Yes! Publish now",
            },
            "publish_confirm",
        ),
        (
            {
                "url": "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1/setup",
                "headings": ["Confirm Series Sync"],
                "buttons": [{"text": "Continue", "disabled": False}],
                "inputs": [],
                "alerts": ["Optional preview"],
                "body_snippet": "Something brand new",
            },
            "unknown",
        ),
    ]

    for snap, expected in cases:
        assert nucleus._classify_nucleus_screen(snap) == expected

    summary = nucleus._format_screen_summary(
        {
            "url": "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1/setup",
            "headings": ["Sermon Setup"],
            "buttons": [
                {"text": "Continue", "disabled": True},
                {"text": "Skip", "disabled": False},
            ],
            "inputs": [{"tag": "input", "type": "text", "placeholder": "Series name"}],
            "alerts": ["Please pick a playlist"],
            "body_snippet": "Need to add it to a playlist?",
        },
        "playlist",
    )
    assert "[Screen Read: playlist]" in summary
    assert "Continue [disabled]" in summary
    assert "Series name" in summary
    assert "Alerts: Please pick a playlist" in summary


async def test_adaptive_wizard_recovers_from_delayed_privacy_and_unexpected_screen(
    app_env, tmp_path
):
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    class WizardState:
        def __init__(self):
            self.screen = "privacy"
            self.privacy_continue_clicks = 0
            self.playlist_selected = ""
            self.playlist_dropdown_open = False
            self.typed = ""

    class AdaptiveLocator:
        def __init__(self, state: WizardState, kind: str, payload=None):
            self.state = state
            self.kind = kind
            self.payload = payload

        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        def filter(self, has=None, has_text=None, has_not_text=None, **_kwargs):
            txt = has_text.pattern if hasattr(has_text, "pattern") else str(has_text or "")
            if self.kind == "box_chain":
                if "Yes, add it to a playlist" in txt:
                    return AdaptiveLocator(self.state, "playlist_box")
                return AdaptiveLocator(self.state, "privacy_box")
            if self.kind == "option_list":
                return AdaptiveLocator(self.state, "playlist_option", txt)
            return self

        def locator(self, selector: str):
            sel = selector.lower()
            if "continue" in sel:
                return AdaptiveLocator(self.state, f"{self.kind}_continue", selector)
            if "combobox" in sel or "select" in sel or "input" in sel:
                return AdaptiveLocator(self.state, f"{self.kind}_dropdown", selector)
            if "option" in sel or "listbox" in sel:
                return AdaptiveLocator(self.state, "option_list", selector)
            return AdaptiveLocator(self.state, "missing", selector)

        def get_by_text(self, text, exact=False):
            s = str(text)
            if "Need to add it to a playlist" in s:
                return AdaptiveLocator(self.state, "playlist_heading")
            if "Choose this sermon" in s:
                return AdaptiveLocator(self.state, "privacy_heading")
            if "Yes, add it to a playlist" in s:
                return AdaptiveLocator(self.state, "playlist_yes_card")
            if "Media Sources" in s:
                return AdaptiveLocator(self.state, "editor_heading")
            return AdaptiveLocator(self.state, "text_marker", s)

        async def scroll_into_view_if_needed(self):
            return None

        async def wait_for(self, state="visible", timeout=0):
            s = self.state.screen
            if state == "hidden":
                if self.kind == "privacy_heading" and s != "privacy":
                    return None
                if self.kind == "playlist_heading" and s != "playlist":
                    return None
                raise PlaywrightTimeoutError("still visible")
            if self.kind in ("privacy_heading", "privacy_box", "privacy_box_continue") and s == "privacy":
                return None
            if self.kind in (
                "playlist_heading",
                "playlist_box",
                "playlist_yes_card",
                "playlist_box_dropdown",
                "playlist_box_continue",
            ) and s == "playlist":
                return None
            if self.kind == "page_continue" and s in ("privacy", "unknown"):
                return None
            if self.kind == "editor_heading" and s == "editor":
                return None
            if self.kind == "playlist_option" and self.state.playlist_dropdown_open:
                return None
            raise PlaywrightTimeoutError(f"not visible on {s}: {self.kind}")

        async def click(self, timeout=0, force=False):
            if self.kind in ("privacy_box_continue", "page_continue"):
                if self.state.screen == "privacy":
                    self.state.privacy_continue_clicks += 1
                    # First two internal clicks stay on privacy; third (outer retry) advances to playlist
                    if self.state.privacy_continue_clicks >= 3:
                        self.state.screen = "playlist"
                elif self.state.screen == "unknown":
                    self.state.screen = "editor"
            elif self.kind == "playlist_box_dropdown":
                self.state.playlist_dropdown_open = True
            elif self.kind == "playlist_option":
                self.state.playlist_selected = "James"
                self.state.playlist_dropdown_open = False
            elif self.kind == "playlist_box_continue":
                assert self.state.playlist_selected == "James"
                self.state.screen = "unknown"

        async def focus(self):
            return None

        async def fill(self, value: str, force=False):
            self.state.typed = value

    class FakeKeyboard:
        def __init__(self, state: WizardState):
            self.state = state

        async def type(self, text: str, delay=0):
            self.state.typed += text

    class FakeAdaptivePage:
        def __init__(self):
            self.state = WizardState()
            self.keyboard = FakeKeyboard(self.state)

        @property
        def url(self) -> str:
            if self.state.screen == "editor":
                return "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1"
            return "https://app.nucleus.church/c/abc/sermons/sermons/sermon_1/setup"

        async def wait_for_timeout(self, ms):
            return None

        async def screenshot(self, path="", full_page=True):
            return b"fake-png"

        async def evaluate(self, _script: str):
            s = self.state.screen
            if s == "privacy":
                return {
                    "url": self.url,
                    "headings": ["Choose this sermon's privacy"],
                    "buttons": [{"text": "Continue", "disabled": False}],
                    "inputs": [],
                    "alerts": [],
                    "body_snippet": "Choose this sermon's privacy Public Hidden Private",
                }
            if s == "playlist":
                return {
                    "url": self.url,
                    "headings": ["Need to add it to a playlist?"],
                    "buttons": [{"text": "Continue", "disabled": False}],
                    "inputs": [{"tag": "input", "role": "combobox", "placeholder": "Playlist"}],
                    "alerts": [],
                    "body_snippet": "Yes, add it to a playlist",
                }
            if s == "unknown":
                return {
                    "url": self.url,
                    "headings": ["Confirm New Podcast Artwork"],
                    "buttons": [{"text": "Continue", "disabled": False}],
                    "inputs": [],
                    "alerts": [],
                    "body_snippet": "Unexpected confirmation interstitial",
                }
            return {
                "url": self.url,
                "headings": ["Sermon Info & Media", "Media Sources"],
                "buttons": [{"text": "Publish", "disabled": False}],
                "inputs": [],
                "alerts": [],
                "body_snippet": "Media Sources",
            }

        def get_by_text(self, text, exact=False):
            return AdaptiveLocator(self.state, "page").get_by_text(text, exact=exact)

        def locator(self, selector: str):
            if selector in ("div, section, form", "div, form, section"):
                return AdaptiveLocator(self.state, "box_chain", selector)
            if "continue" in selector.lower():
                return AdaptiveLocator(self.state, "page_continue", selector)
            if "option" in selector.lower() or "listbox" in selector.lower():
                return AdaptiveLocator(self.state, "option_list", selector)
            return AdaptiveLocator(self.state, "missing", selector)

    fake_page = FakeAdaptivePage()
    logs: list[str] = []
    shots: list[str] = []
    await nucleus._fill_wizard_steps(
        fake_page,
        {
            "title": "Patience",
            "sermon_date": "2026-12-13",
            "playlist_name": "James",
            "nucleus_privacy": "public",
            "nucleus_playlist_position": "Add to Bottom",
        },
        dict(nucleus.DEFAULT_NUCLEUS_SELECTORS),
        5000,
        logs.append,
        screenshot_dir=tmp_path,
        screenshots=shots,
        settings=app_env["settings"],
    )

    assert fake_page.state.screen == "editor"
    assert fake_page.state.playlist_selected == "James"
    assert any("[Screen Read: privacy]" in line for line in logs)
    assert any("[Screen Read: unknown]" in line for line in logs)
    assert "nucleus_stuck_privacy.png" in shots
    assert any(name.startswith("nucleus_unexpected_") for name in shots)


def test_vision_ai_action_parsing_and_safety_guardrails():
    from app.services import vision_ai

    valid_click = vision_ai.parse_ai_navigation_action(
        '```json\n{"action": "click_text", "target": "Continue", "reason": "Move forward"}\n```'
    )
    assert valid_click == {"action": "click_text", "target": "Continue", "reason": "Move forward"}

    valid_fill = vision_ai.parse_ai_navigation_action(
        '{"action": "fill_input", "placeholder": "Chapter", "value": "5", "reason": "Fill chapter"}'
    )
    assert valid_fill == {
        "action": "fill_input",
        "placeholder": "Chapter",
        "value": "5",
        "reason": "Fill chapter",
    }

    valid_key = vision_ai.parse_ai_navigation_action(
        '{"action": "press_key", "key": "enter", "reason": "Submit"}'
    )
    assert valid_key == {"action": "press_key", "key": "Enter", "reason": "Submit"}

    for bad_target in ("Delete Sermon", "Cancel", "Sign Out"):
        blocked = vision_ai.parse_ai_navigation_action(
            json.dumps({"action": "click_text", "target": bad_target, "reason": "test"})
        )
        assert blocked["action"] == "none"
        assert "destructive" in blocked["reason"].lower()

    assert vision_ai.parse_ai_navigation_action("not json")["action"] == "none"


def test_ai_vision_settings_roundtrip_and_ollama_test_endpoint(app_env, monkeypatch):
    import httpx
    from app.database import get_setting

    client = app_env["client"]
    settings = app_env["settings"]
    client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin-test-pass"},
    )

    put_res = client.put(
        "/api/settings",
        json={
            "ai_vision_enabled": True,
            "ai_vision_provider": "ollama",
            "ai_vision_base_url": "http://192.168.32.104:11434",
            "ai_vision_model": "qwen2.5vl:7b",
            "ai_vision_api_key": "local-secret-token",
        },
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["ai_vision_enabled"] is True
    assert body["ai_vision_provider"] == "ollama"
    assert body["ai_vision_base_url"] == "http://192.168.32.104:11434"
    assert body["ai_vision_model"] == "qwen2.5vl:7b"
    assert body["has_ai_vision_api_key"] is True
    assert "local-secret-token" not in json.dumps(body)
    assert get_setting("ai_vision_api_key", settings) == "local-secret-token"

    class FakeResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class FakeAsyncClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url: str, headers=None):
            assert url == "http://192.168.32.104:11434/api/tags"
            assert headers == {"Authorization": "Bearer local-secret-token"}
            return FakeResp({"models": [{"name": "qwen2.5vl:7b"}, {"name": "llama3.2:3b"}]})

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    test_res = client.post(
        "/api/settings/ai-vision/test",
        json={
            "provider": "ollama",
            "base_url": "http://192.168.32.104:11434",
            "model": "qwen2.5vl:7b",
        },
    )
    assert test_res.status_code == 200
    diag = test_res.json()
    assert diag["ok"] is True
    assert diag["model_installed"] is True
    assert "qwen2.5vl:7b" in diag["available_models"]
