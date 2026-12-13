from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable

from playwright.async_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, async_playwright

from app.config import Settings, get_settings
from app.database import get_setting
from app.services import vision_ai
from app.template_engine import format_date_nucleus, format_time_nucleus

LEGACY_LOGIN_URL = "https://app.nucleus.church/login"
DEFAULT_LOGIN_URL = "https://app.nucleus.church/accounts/sign-in"

DEFAULT_NUCLEUS_SELECTORS: dict[str, Any] = {
    "login_url": DEFAULT_LOGIN_URL,
    "sermons_url": "https://app.nucleus.church/sermons",
    "email_input": 'input[type="email"], input[name="email"], input[placeholder*="email" i]',
    "password_input": 'input[type="password"], input[name="password"]',
    "login_submit": 'button[type="submit"], button:has-text("Sign In"), button:has-text("Sign in"), button:has-text("Log in"), button:has-text("Continue")',
    "post_login_wait_ms": 4000,
    "sermons_nav_link": 'a[href*="sermon" i], a:has-text("Sermons")',
    "create_sermon_button": 'button:has-text("Create Sermon"), a:has-text("Create Sermon"), button:has-text("New Sermon"), button:has-text("Add Sermon")',
    "continue_button": 'button:has-text("Continue")',
    "wizard_create_sermon_button": 'button:has-text("Create Sermon")',
    "title_input": 'input[name="title"], input[placeholder*="title" i], input[aria-label*="title" i], input[type="text"]',
    "date_input": 'input[placeholder*="/" i], input[name*="date" i], input[type="date"]',
    "time_input": 'input[placeholder*=":" i], input[name*="time" i], input[type="time"]',
    "speaker_trigger": 'input[placeholder*="Choose existing speaker" i], [placeholder*="Choose existing speaker" i], input[placeholder*="speaker" i], button[aria-label*="speaker" i], [data-testid*="speaker"]',
    "speaker_search_input": 'input[placeholder*="speaker" i], input[role="combobox"], input[type="text"], input[type="search"]',
    "speaker_create_button": 'button:has-text("Create"), button:has-text("Add")',
    "speaker_fallback_name": "Guest Speaker",
    "series_trigger": 'button[aria-label*="series" i], [data-testid*="series"], select[name*="series" i], input[placeholder*="series" i]',
    "series_search_input": 'input[placeholder*="series" i], input[placeholder*="search" i]',
    "series_create_button": 'button:has-text("Create"), button:has-text("Add")',
    "description_input": '[contenteditable="true"], textarea[name*="description" i], textarea[placeholder*="description" i], textarea',
    "scripture_input": 'input[name*="scripture" i], input[placeholder*="scripture" i], input[name*="passage" i]',
    "youtube_url_input": 'input[placeholder*="vimeo" i], input[placeholder*="youtube" i], input[name*="video" i]',
    "add_image_button": 'button:has-text("+ Add Image"), label:has-text("+ Add Image"), button:has-text("Add Image"), label:has-text("Add Image"), :text-is("+ Add Image")',
    "add_audio_button": 'button:has-text("+ Add Audio"), label:has-text("+ Add Audio"), button:has-text("Add Audio"), label:has-text("Add Audio"), :text-is("+ Add Audio")',
    "audio_file_input": 'input[type="file"][accept*="audio" i], input[type="file"][accept*="m4a" i], input[type="file"][accept*="mp3" i], input[type="file"]:not([accept*="image" i])',
    "thumbnail_file_input": 'input[type="file"][accept*="image" i], input[type="file"][accept*="jpg" i], input[type="file"][accept*="jpeg" i], input[type="file"][accept*="png" i]',
    "publish_button": 'button:has-text("Publish")',
    "publish_confirm_button": 'button:has-text("Yes! Publish now"), button:has-text("Publish Now"), button:has-text("Confirm")',
    "step_timeout_ms": 20000,
    "upload_timeout_ms": 180000,
}


def _resolve_speaker_list(job: dict[str, Any]) -> list[str]:
    """Return ordered list of plain speaker names (without titles) for Nucleus."""
    raw_speakers = job.get("speakers")
    names: list[str] = []
    if isinstance(raw_speakers, list) and raw_speakers:
        for item in raw_speakers:
            if isinstance(item, dict):
                clean = str(item.get("name") or "").strip()
                if clean:
                    names.append(clean)
            elif isinstance(item, str) and item.strip():
                names.append(item.strip())
    if not names:
        fallback = str(job.get("speaker_name") or "").strip()
        if fallback:
            names = [part.strip() for part in fallback.split(",") if part.strip()] or [fallback]
    return names


def _normalize_verse_for_input(value: str, input_type: str = "number") -> str:
    """Normalize chapter/verse text for numeric vs. free-text inputs."""
    clean = (value or "").strip()
    if not clean:
        return ""
    if (input_type or "").lower() == "number":
        match = re.match(r"^\d+", clean)
        return match.group(0) if match else ""
    return clean


def load_nucleus_selectors(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    cfg.ensure_directories()
    path = cfg.nucleus_selectors_path
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_NUCLEUS_SELECTORS, indent=2), encoding="utf-8")
        return dict(DEFAULT_NUCLEUS_SELECTORS)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            merged = dict(DEFAULT_NUCLEUS_SELECTORS)
            merged.update(loaded)
            if str(merged.get("login_url", "")).strip() == LEGACY_LOGIN_URL:
                merged["login_url"] = DEFAULT_LOGIN_URL
                path.write_text(json.dumps(merged, indent=2), encoding="utf-8")
            return merged
    except json.JSONDecodeError:
        pass
    return dict(DEFAULT_NUCLEUS_SELECTORS)


def save_nucleus_selectors(data: dict[str, Any], settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    cfg.ensure_directories()
    merged = dict(DEFAULT_NUCLEUS_SELECTORS)
    merged.update(data)
    cfg.nucleus_selectors_path.write_text(
        json.dumps(merged, indent=2), encoding="utf-8"
    )
    return merged


def _split_selectors(selector_csv: str) -> list[str]:
    return [part.strip() for part in selector_csv.split(",") if part.strip()]


async def _find_first_locator(
    page: Page | Locator, selector_csv: str, timeout_ms: int = 10000, visible_only: bool = True
) -> Locator | None:
    """Try comma-separated Playwright selectors in order and return the first match."""
    selectors = _split_selectors(selector_csv)
    per_try = max(1200, timeout_ms // max(1, len(selectors)))
    for sel in selectors:
        if visible_only:
            target_sel = (
                sel if ("visible=true" in sel or ":visible" in sel) else f"{sel} >> visible=true"
            )
            state = "visible"
        else:
            target_sel = sel
            state = "attached"
        loc = page.locator(target_sel).first
        try:
            await loc.wait_for(state=state, timeout=per_try)
            return loc
        except PlaywrightTimeoutError:
            continue
    return None


async def _capture_screenshot(page: Page, screenshot_dir: Path, name: str) -> str:
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", name)
    if not safe_name.endswith(".png"):
        safe_name = f"{safe_name}.png"
    target = screenshot_dir / safe_name
    await page.screenshot(path=str(target), full_page=True)
    return safe_name


def _resolve_login_url(selectors: dict[str, Any], cfg: Settings) -> str:
    nucleus_url = get_setting("nucleus_url", cfg).strip()
    if (
        nucleus_url
        and nucleus_url.rstrip("/") != "https://app.nucleus.church"
        and nucleus_url != LEGACY_LOGIN_URL
    ):
        return nucleus_url
    sel_url = str(selectors.get("login_url") or "").strip()
    if sel_url and sel_url != LEGACY_LOGIN_URL:
        return sel_url
    return DEFAULT_LOGIN_URL


async def _login_nucleus(
    page: Page,
    selectors: dict[str, Any],
    email: str,
    password: str,
    timeout_ms: int,
    cfg: Settings,
) -> None:
    login_url = _resolve_login_url(selectors, cfg)
    await page.goto(login_url, wait_until="domcontentloaded", timeout=timeout_ms)
    await page.wait_for_timeout(1200)

    # Nucleus may open on the "Let's sign up!" page with "Already have an account? Sign In"
    signup_marker = page.get_by_text(
        re.compile(r"Already have an account|Let'?s sign up", re.I), exact=False
    ).first
    try:
        await signup_marker.wait_for(state="visible", timeout=2000)
        sign_in_switch = (
            page.locator(
                'a:has-text("Sign In"), button:has-text("Sign In"), [role="button"]:has-text("Sign In"), '
                'a:has-text("Sign in"), button:has-text("Sign in"), '
                'a:has-text("Log in"), button:has-text("Log in")'
            )
            .filter(has_not_text=re.compile(r"Nucleus\s*1", re.I))
            .last
        )
        switched = await _click_if_visible(sign_in_switch, timeout_ms=2500)
        if not switched:
            switched = await _click_if_visible(
                page.get_by_text("Sign In", exact=True).last, timeout_ms=1500
            )
        if switched:
            await page.wait_for_timeout(1500)
    except PlaywrightTimeoutError:
        pass

    email_loc = await _find_first_locator(page, str(selectors["email_input"]), timeout_ms)
    if email_loc is None:
        raise RuntimeError(f"Could not locate Nucleus email input ({selectors['email_input']})")
    await email_loc.fill(email)

    # Support both single-page login (email+password) and 2-step login (email -> Continue -> password)
    pass_loc = await _find_first_locator(
        page, str(selectors["password_input"]), timeout_ms=2500
    )
    if pass_loc is None:
        cont_btn = await _find_first_locator(
            page,
            'button:has-text("Continue"), button:has-text("Next"), button[type="submit"]',
            timeout_ms=3000,
        )
        if cont_btn is not None:
            await cont_btn.click()
        else:
            await email_loc.press("Enter")
        await page.wait_for_timeout(1200)
        pass_loc = await _find_first_locator(
            page, str(selectors["password_input"]), timeout_ms
        )

    if pass_loc is None:
        raise RuntimeError(f"Could not locate Nucleus password input ({selectors['password_input']})")
    await pass_loc.fill(password)

    submit_loc = await _find_first_locator(page, str(selectors["login_submit"]), timeout_ms=4000)
    if submit_loc is None:
        submit_loc = await _find_first_locator(
            page, 'button:has-text("Continue"), button[type="submit"]', timeout_ms=2500
        )
    if submit_loc is not None:
        await submit_loc.click()
    else:
        await pass_loc.press("Enter")
    await page.wait_for_timeout(int(selectors.get("post_login_wait_ms", 4000)))

    # Check if still on login/sign-up page with visible password input or sign-up form
    if any(tok in page.url.lower() for tok in ("login", "sign-in", "signin", "sign-up", "signup")):
        still_login = await _find_first_locator(
            page, str(selectors["password_input"]), timeout_ms=2000
        )
        still_signup = await _click_if_visible(signup_marker, timeout_ms=500)
        if still_login is not None or still_signup:
            raise RuntimeError(
                "Nucleus login did not leave the login page. Check email/password or 2FA settings."
            )


async def _open_create_sermon(
    page: Page, selectors: dict[str, Any], timeout_ms: int
) -> None:
    sermons_url = str(selectors.get("sermons_url") or "").strip()
    if sermons_url:
        await page.goto(sermons_url, wait_until="domcontentloaded", timeout=timeout_ms)
    else:
        nav_loc = await _find_first_locator(
            page, str(selectors.get("sermons_nav_link", "")), timeout_ms
        )
        if nav_loc is not None:
            await nav_loc.click()

    await page.wait_for_timeout(1500)
    create_btn = await _find_first_locator(
        page, str(selectors["create_sermon_button"]), timeout_ms
    )
    if create_btn is None:
        raise RuntimeError(
            f"Could not find Create Sermon button ({selectors['create_sermon_button']}). "
            "Use 'Inspect Sermon Form' in Admin Settings to update selectors."
        )
    await create_btn.click()
    await page.wait_for_timeout(1500)


def _require_nucleus_creds(settings: Settings | None = None) -> tuple[str, str]:
    cfg = settings or get_settings()
    email = get_setting("nucleus_email", cfg).strip()
    password = get_setting("nucleus_password", cfg).strip()
    if not email or not password:
        raise RuntimeError(
            "Nucleus email and password must be configured in Admin Settings."
        )
    return email, password


async def test_connection(
    screenshot_dir: Path, settings: Settings | None = None
) -> dict[str, Any]:
    """Verify Nucleus login in headless Chromium and save a verification screenshot."""
    cfg = settings or get_settings()
    email, password = _require_nucleus_creds(cfg)
    selectors = load_nucleus_selectors(cfg)
    timeout_ms = int(selectors.get("step_timeout_ms", 20000))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        try:
            await _login_nucleus(page, selectors, email, password, timeout_ms, cfg)
            shot = await _capture_screenshot(page, screenshot_dir, "nucleus_test_login.png")
            return {
                "ok": True,
                "current_url": page.url,
                "screenshot": shot,
                "message": "Successfully logged into Nucleus.",
            }
        except Exception as exc:
            shot = await _capture_screenshot(page, screenshot_dir, "nucleus_test_error.png")
            return {
                "ok": False,
                "current_url": page.url,
                "screenshot": shot,
                "message": str(exc),
            }
        finally:
            await context.close()
            await browser.close()


async def inspect_sermon_form(
    screenshot_dir: Path, settings: Settings | None = None
) -> dict[str, Any]:
    """Open Nucleus Create Sermon form, take a screenshot, and return interactive field metadata."""
    cfg = settings or get_settings()
    email, password = _require_nucleus_creds(cfg)
    selectors = load_nucleus_selectors(cfg)
    timeout_ms = int(selectors.get("step_timeout_ms", 20000))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        try:
            await _login_nucleus(page, selectors, email, password, timeout_ms, cfg)
            await _open_create_sermon(page, selectors, timeout_ms)
            shot = await _capture_screenshot(page, screenshot_dir, "nucleus_form_inspect.png")
            elements = await page.evaluate(
                """() => {
                    const nodes = document.querySelectorAll(
                        'input, textarea, select, button, [role="combobox"], [contenteditable="true"]'
                    );
                    return Array.from(nodes).slice(0, 80).map(el => ({
                        tag: el.tagName.toLowerCase(),
                        type: el.getAttribute('type') || '',
                        name: el.getAttribute('name') || '',
                        id: el.getAttribute('id') || '',
                        placeholder: el.getAttribute('placeholder') || '',
                        aria_label: el.getAttribute('aria-label') || '',
                        role: el.getAttribute('role') || '',
                        accept: el.getAttribute('accept') || '',
                        text: (el.innerText || '').trim().slice(0, 60)
                    }));
                }"""
            )
            return {
                "ok": True,
                "current_url": page.url,
                "screenshot": shot,
                "elements": elements,
                "message": f"Inspected {len(elements)} form elements on Create Sermon page.",
            }
        except Exception as exc:
            shot = await _capture_screenshot(page, screenshot_dir, "nucleus_inspect_error.png")
            return {
                "ok": False,
                "current_url": page.url,
                "screenshot": shot,
                "elements": [],
                "message": str(exc),
            }
        finally:
            await context.close()
            await browser.close()


async def _wait_for_upload_and_settle(
    page: Page,
    timeout_ms: int,
    log_cb: Callable[[str], None],
    prior_url: str | None = None,
) -> None:
    """Wait for visible upload/saving indicators and network activity to settle."""
    await page.wait_for_timeout(1500)
    deadline = time.monotonic() + max(timeout_ms, 5000) / 1000.0
    logged_waiting = False

    while time.monotonic() < deadline:
        busy = await page.evaluate(
            """() => {
                const isVisible = (el) => {
                    if (!el) return false;
                    const style = window.getComputedStyle(el);
                    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
                        return false;
                    }
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0;
                };
                const indicators = document.querySelectorAll('[role="progressbar"], progress, [aria-busy="true"]');
                for (const el of indicators) {
                    if (isVisible(el)) return true;
                }
                const nodes = document.querySelectorAll('button[disabled], [role="status"], span, p, div');
                for (const node of nodes) {
                    if (node.children.length === 0 && isVisible(node)) {
                        const text = (node.textContent || '').trim();
                        if (/\\b(uploading|processing audio|saving)\\b/i.test(text)) {
                            return true;
                        }
                    }
                }
                return false;
            }"""
        )

        if not busy:
            if prior_url is not None and page.url == prior_url:
                try:
                    await page.wait_for_load_state("networkidle", timeout=5000)
                except PlaywrightTimeoutError:
                    pass
                if page.url != prior_url or time.monotonic() + 2 >= deadline:
                    return
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except PlaywrightTimeoutError:
                pass
            return

        if not logged_waiting:
            log_cb("Waiting for Nucleus upload/publish to finish...")
            logged_waiting = True
        await page.wait_for_timeout(1000)


async def _click_continue(
    page: Page,
    selectors: dict[str, Any],
    timeout_ms: int,
    container: Locator | None = None,
) -> None:
    await page.wait_for_timeout(350)
    scope: Page | Locator = container if container is not None else page
    btn = None
    enabled_loc = scope.locator('button:has-text("Continue"):not([disabled]) >> visible=true')
    candidate = enabled_loc.first if container is not None else enabled_loc.last
    try:
        await candidate.wait_for(state="visible", timeout=min(4000, timeout_ms))
        btn = candidate
    except PlaywrightTimeoutError:
        btn = await _find_first_locator(
            scope, str(selectors.get("continue_button", 'button:has-text("Continue")')), timeout_ms
        )
    if btn is None:
        raise RuntimeError("Could not find Continue button on Nucleus wizard step.")
    await btn.scroll_into_view_if_needed()
    try:
        await btn.click(timeout=4000)
    except PlaywrightTimeoutError:
        await btn.click(force=True, timeout=4000)
    await page.wait_for_timeout(1000)


async def _click_if_visible(
    loc: Locator, timeout_ms: int = 2000, force: bool = False
) -> bool:
    try:
        await loc.wait_for(state="visible", timeout=timeout_ms)
        try:
            await loc.scroll_into_view_if_needed()
        except Exception:
            pass
        await loc.click(timeout=max(timeout_ms, 2500), force=force)
        return True
    except PlaywrightTimeoutError:
        return False


async def _is_visible_quick(loc: Locator, timeout_ms: int = 400) -> bool:
    try:
        await loc.wait_for(state="visible", timeout=timeout_ms)
        return True
    except PlaywrightTimeoutError:
        return False


async def _read_screen_snapshot(page: Page) -> dict[str, Any]:
    """Capture a lightweight snapshot of visible headings, buttons, inputs, alerts, and text."""
    empty: dict[str, Any] = {
        "url": str(getattr(page, "url", "") or ""),
        "headings": [],
        "buttons": [],
        "inputs": [],
        "alerts": [],
        "body_snippet": "",
    }
    eval_fn = getattr(page, "evaluate", None)
    if not callable(eval_fn):
        return empty
    try:
        raw = await eval_fn(
            """() => {
                const isVis = (el) => {
                    if (!el) return false;
                    const st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') {
                        return false;
                    }
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0;
                };
                const norm = (s) => (s || '').replace(/\\s+/g, ' ').trim();
                const headings = [];
                const seenH = new Set();
                for (const el of document.querySelectorAll('h1, h2, h3, [role="heading"]')) {
                    if (!isVis(el)) continue;
                    const t = norm(el.innerText);
                    if (t && !seenH.has(t)) {
                        seenH.add(t);
                        headings.push(t.slice(0, 100));
                        if (headings.length >= 6) break;
                    }
                }
                const buttons = [];
                for (const el of document.querySelectorAll('button, a, [role="button"]')) {
                    if (!isVis(el)) continue;
                    const t = norm(el.innerText || el.getAttribute('aria-label') || '');
                    if (!t) continue;
                    const disabled = Boolean(el.disabled || el.getAttribute('aria-disabled') === 'true');
                    buttons.push({ text: t.slice(0, 60), disabled });
                    if (buttons.length >= 15) break;
                }
                const inputs = [];
                for (const el of document.querySelectorAll(
                    'input:not([type="hidden"]), textarea, select, [role="combobox"], [contenteditable="true"]'
                )) {
                    if (!isVis(el)) continue;
                    inputs.push({
                        tag: el.tagName.toLowerCase(),
                        type: el.getAttribute('type') || '',
                        placeholder: (el.getAttribute('placeholder') || '').slice(0, 60),
                        aria_label: (el.getAttribute('aria-label') || '').slice(0, 60),
                        role: el.getAttribute('role') || '',
                    });
                    if (inputs.length >= 15) break;
                }
                const alerts = [];
                const seenA = new Set();
                for (const el of document.querySelectorAll('[role="alert"], [aria-live="assertive"], [class*="error" i]')) {
                    if (!isVis(el)) continue;
                    const t = norm(el.innerText);
                    if (t && !seenA.has(t)) {
                        seenA.add(t);
                        alerts.push(t.slice(0, 120));
                        if (alerts.length >= 4) break;
                    }
                }
                const bodySnippet = norm(document.body ? document.body.innerText : '').slice(0, 500);
                return {
                    url: window.location.href || '',
                    headings,
                    buttons,
                    inputs,
                    alerts,
                    body_snippet: bodySnippet,
                };
            }"""
        )
        if isinstance(raw, dict):
            return raw
    except Exception:
        pass
    return empty


def _classify_nucleus_screen(snapshot: dict[str, Any]) -> str:
    """Identify which Nucleus screen is currently displayed from its visible DOM snapshot."""
    url_low = str(snapshot.get("url") or "").lower()
    headings = [str(h) for h in (snapshot.get("headings") or [])]
    buttons = snapshot.get("buttons") or []
    btn_texts = [
        str(b.get("text") if isinstance(b, dict) else b)
        for b in buttons
    ]
    inputs = snapshot.get("inputs") or []
    body = str(snapshot.get("body_snippet") or "")
    combined = " ".join(headings + btn_texts + [body]).lower()

    if "media sources" in combined or "sermon info & media" in combined:
        return "editor"
    if "ready to publish this sermon" in combined or "yes! publish now" in combined:
        return "publish_confirm"
    if "let's sign up" in combined or "let’s sign up" in combined or "already have an account" in combined:
        return "signup"

    has_auth_input = any(
        isinstance(inp, dict)
        and (
            (inp.get("type") or "").lower() in ("email", "password")
            or "email" in ((inp.get("placeholder") or "") + (inp.get("aria_label") or "")).lower()
            or "password" in ((inp.get("placeholder") or "") + (inp.get("aria_label") or "")).lower()
        )
        for inp in inputs
    )
    if any(tok in url_low for tok in ("/sign-in", "/signin", "/login")) and has_auth_input:
        return "login"

    if "need to add it to a playlist" in combined or "yes, add it to a playlist" in combined:
        return "playlist"
    if "choose this sermon" in combined and "privacy" in combined:
        return "privacy"

    has_date_time_input = any(
        isinstance(inp, dict)
        and (
            (inp.get("type") or "").lower() in ("date", "time")
            or any(
                k in (inp.get("placeholder") or "").lower()
                for k in ("/", ":", "mm/dd", "date", "time")
            )
        )
        for inp in inputs
    )
    has_create_btn = any("create sermon" in bt.lower() for bt in btn_texts)
    if (
        "date & time" in combined
        or "date and time" in combined
        or "add the date" in combined
        or (has_create_btn and has_date_time_input and "/new" in url_low)
    ):
        return "date_time"

    if (
        "who's speaking" in combined
        or "who’s speaking" in combined
        or "who is speaking" in combined
        or "choose existing speaker" in combined
    ):
        return "speakers"

    if "add a brief description" in combined or "brief description" in combined:
        return "description"

    has_title_input = any(
        isinstance(inp, dict)
        and (
            (inp.get("type") or "").lower() in ("", "text")
            or "title" in ((inp.get("placeholder") or "") + (inp.get("aria_label") or "")).lower()
        )
        for inp in inputs
    )
    if (
        "sermon title" in combined
        or "what is this sermon" in combined
        or ("/new" in url_low and has_title_input)
    ):
        return "title"

    return "unknown"


def _format_screen_summary(snapshot: dict[str, Any], screen_kind: str | None = None) -> str:
    """Format a compact 1-line screen-reader summary suitable for Activity Logs."""
    kind = screen_kind or _classify_nucleus_screen(snapshot)
    url = str(snapshot.get("url") or "unknown")
    headings = ", ".join(str(h) for h in (snapshot.get("headings") or [])[:4]) or "none"

    btn_parts: list[str] = []
    for btn in (snapshot.get("buttons") or [])[:8]:
        if isinstance(btn, dict):
            txt = str(btn.get("text") or "").strip()
            if txt:
                btn_parts.append(f"{txt} [disabled]" if btn.get("disabled") else txt)
        elif btn:
            btn_parts.append(str(btn))
    buttons_desc = ", ".join(btn_parts) or "none"

    field_parts: list[str] = []
    for inp in (snapshot.get("inputs") or [])[:6]:
        if isinstance(inp, dict):
            desc = (
                inp.get("placeholder")
                or inp.get("aria_label")
                or inp.get("type")
                or inp.get("role")
                or inp.get("tag")
                or "input"
            )
            field_parts.append(str(desc))
        elif inp:
            field_parts.append(str(inp))
    fields_desc = ", ".join(field_parts) or "none"

    alerts_desc = "; ".join(str(a) for a in (snapshot.get("alerts") or [])[:2])
    summary = (
        f"[Screen Read: {kind}] URL={url} | Headings: {headings} | "
        f"Buttons: {buttons_desc} | Fields: {fields_desc}"
    )
    if alerts_desc:
        summary += f" | Alerts: {alerts_desc}"
    return summary


async def _log_screen_read(
    page: Page, log_cb: Callable[[str], None], prefix: str = ""
) -> tuple[dict[str, Any], str]:
    snapshot = await _read_screen_snapshot(page)
    kind = _classify_nucleus_screen(snapshot)
    summary = _format_screen_summary(snapshot, kind)
    log_cb(f"{prefix} {summary}".strip() if prefix else summary)
    return snapshot, kind


async def _try_vision_ai_recovery(
    page: Page,
    goal: str,
    log_cb: Callable[[str], None],
    settings: Settings | None = None,
) -> bool:
    """Optionally ask self-hosted Vision AI for one safe UI recovery step when stuck."""
    try:
        if not vision_ai.is_vision_ai_enabled(settings):
            return False
    except Exception:
        return False

    snapshot = await _read_screen_snapshot(page)
    summary = _format_screen_summary(snapshot)
    try:
        shot_bytes = await page.screenshot(full_page=False)
    except Exception:
        shot_bytes = b""

    suggestion = await vision_ai.suggest_recovery_action(
        shot_bytes, summary, goal, settings=settings
    )
    action = str(suggestion.get("action") or "none")
    reason = str(suggestion.get("reason") or "")
    log_cb(f"[Local AI] Suggested action={action} ({reason or 'no reason'})")

    if action == "click_text":
        target = str(suggestion.get("target") or "").strip()
        if not target:
            return False
        btn = (
            page.locator('button, a, [role="button"], [role="option"]')
            .filter(has_text=target)
            .first
        )
        if await _click_if_visible(btn, timeout_ms=2500, force=True):
            await page.wait_for_timeout(1000)
            return True
        txt = page.get_by_text(target, exact=False).first
        if await _click_if_visible(txt, timeout_ms=2000, force=True):
            await page.wait_for_timeout(1000)
            return True
        return False

    if action == "fill_input":
        ph = str(suggestion.get("placeholder") or "").strip()
        val = str(suggestion.get("value") or "")
        safe_ph = ph.replace('"', '\\"')
        loc = await _find_first_locator(
            page,
            f'input[placeholder*="{safe_ph}" i], textarea[placeholder*="{safe_ph}" i], '
            f'input[aria-label*="{safe_ph}" i]',
            timeout_ms=2500,
        )
        if loc is not None:
            await loc.click(force=True)
            await loc.fill(val)
            await page.wait_for_timeout(400)
            return True
        return False

    if action == "press_key":
        key = str(suggestion.get("key") or "")
        if key:
            await page.keyboard.press(key)
            await page.wait_for_timeout(500)
            return True
        return False

    if action == "wait":
        await page.wait_for_timeout(1500)
        return True

    return False


async def _focus_combobox_and_type(
    page: Page, input_loc: Locator | None, text: str
) -> None:
    """Focus a react-select combobox input without hanging on placeholder pointer interception."""
    if input_loc is not None:
        try:
            await input_loc.focus()
        except Exception:
            await _click_if_visible(input_loc, timeout_ms=2000, force=True)
        try:
            await input_loc.fill("", force=True)
        except Exception:
            pass
    await page.keyboard.type(text, delay=20)


async def _fill_nucleus_speakers(
    page: Page,
    speaker_names: list[str],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    """Enter one or more plain speaker names on Nucleus 'Who's speaking?' step."""
    trigger = await _find_first_locator(
        page,
        str(selectors.get("speaker_trigger", 'input[placeholder*="speaker" i]')),
        timeout_ms=timeout_ms,
    )
    if trigger is None:
        trigger = page.get_by_text("Choose existing speaker", exact=False).first
        await trigger.wait_for(state="visible", timeout=timeout_ms)

    try:
        await trigger.click(timeout=3000)
    except PlaywrightTimeoutError:
        await trigger.click(force=True, timeout=3000)
    await page.wait_for_timeout(300)

    input_loc = await _find_first_locator(
        page,
        str(selectors.get("speaker_search_input", 'input[type="text"], input[role="combobox"]')),
        timeout_ms=3000,
    )

    for name in speaker_names:
        log_cb(f"Adding Nucleus speaker '{name}'...")
        await _focus_combobox_and_type(page, input_loc, name)
        await page.wait_for_timeout(450)

        option = (
            page.locator(
                '[role="option"], [id*="-option-"], [role="listbox"] > *, [class*="option" i]'
            )
            .filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$", re.I))
            .first
        )
        clicked = await _click_if_visible(option, timeout_ms=1200, force=True)
        if not clicked:
            await page.keyboard.press("Enter")
        await page.wait_for_timeout(350)


async def _select_dropdown_option(
    page: Page,
    container: Locator,
    placeholder_or_label: str,
    desired_value: str,
    match_prefix_colon: bool = False,
) -> bool:
    """Open a custom or react-select dropdown inside container and select desired_value."""
    trigger = container.locator(
        f'button:has-text("{placeholder_or_label}"), [role="combobox"]:has-text("{placeholder_or_label}"), :text("{placeholder_or_label}")'
    ).last
    clicked_trigger = await _click_if_visible(trigger, timeout_ms=2000, force=False)
    if not clicked_trigger:
        clicked_trigger = await _click_if_visible(trigger, timeout_ms=1500, force=True)
    if not clicked_trigger:
        return False
    await page.wait_for_timeout(350)

    menu_open = await _is_visible_quick(
        page.locator(
            '[role="listbox"], [id*="-listbox"], [role="option"], [id*="-option-"], input[aria-expanded="true"]'
        ).first,
        timeout_ms=400,
    )
    if not menu_open:
        control_loc = (
            container.locator('[class*="control" i]')
            .filter(has_text=placeholder_or_label)
            .last
        )
        if await _click_if_visible(control_loc, timeout_ms=1200, force=True):
            await page.wait_for_timeout(350)

    search_input = page.locator(
        'input[placeholder*="search" i]:visible, input[type="search"]:visible'
    ).first
    if await _click_if_visible(search_input, timeout_ms=400, force=True):
        await search_input.fill(desired_value)
        await page.wait_for_timeout(300)
    else:
        for open_combo in (
            container.locator('input[aria-expanded="true"]').first,
            page.locator('input[aria-expanded="true"]').first,
        ):
            try:
                await open_combo.wait_for(state="visible", timeout=400)
                await open_combo.focus()
                try:
                    await open_combo.fill("", force=True)
                except Exception:
                    pass
                break
            except PlaywrightTimeoutError:
                continue
        await page.keyboard.type(desired_value, delay=15)
        await page.wait_for_timeout(350)

    opt_sel = (
        '[role="option"], [id*="-option-"], [role="listbox"] > *, '
        '[id*="-listbox"] > *, [class*="menu" i] [class*="option" i]'
    )
    menu_scope = page.locator('[role="listbox"], [id*="-listbox"], [class*="menu" i]').last

    async def _click_option(loc: Locator, timeout_ms: int = 1200) -> bool:
        try:
            await loc.wait_for(state="attached", timeout=timeout_ms)
            try:
                await loc.scroll_into_view_if_needed()
            except Exception:
                pass
            await loc.click(timeout=max(timeout_ms, 2000), force=True)
            return True
        except PlaywrightTimeoutError:
            return False

    if match_prefix_colon:
        pattern = re.compile(rf"^\s*{re.escape(desired_value)}\s*:", re.I)
        if await _click_option(page.locator(opt_sel).filter(has_text=pattern).first):
            return True
        if await _click_option(menu_scope.locator("div, li, button").filter(has_text=pattern).last):
            return True

    exact_pat = re.compile(rf"^\s*{re.escape(desired_value)}\s*$", re.I)
    if await _click_option(page.locator(opt_sel).filter(has_text=exact_pat).first):
        return True
    if await _click_option(menu_scope.get_by_text(desired_value, exact=True).last):
        return True

    if await _click_option(
        page.locator(opt_sel).filter(has_text=desired_value).first, timeout_ms=1000
    ):
        return True
    return await _click_option(
        menu_scope.get_by_text(desired_value, exact=False).last, timeout_ms=1000
    )


async def _step_wizard_title(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    log_cb("Entering sermon title...")
    title_loc = await _find_first_locator(page, str(selectors["title_input"]), timeout_ms)
    if title_loc is None:
        raise RuntimeError(f"Title input not found ({selectors['title_input']})")
    await title_loc.fill(job["title"])
    await _click_continue(page, selectors, timeout_ms)


async def _step_wizard_description(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    desc_heading = page.get_by_text("Add a brief description", exact=False).first
    if await _click_if_visible(desc_heading, timeout_ms=4000) or (
        await _find_first_locator(page, str(selectors["description_input"]), 2500) is not None
    ):
        desc_text = (job.get("description") or "").strip()
        if desc_text:
            log_cb("Filling brief description...")
            desc_loc = await _find_first_locator(page, str(selectors["description_input"]), 4000)
            if desc_loc is not None:
                await desc_loc.click()
                try:
                    await desc_loc.fill(desc_text)
                except Exception:
                    await page.keyboard.type(desc_text)
        await _click_continue(page, selectors, timeout_ms)


async def _step_wizard_speakers(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    speaker_names = _resolve_speaker_list(job)
    if not speaker_names:
        speaker_names = [str(selectors.get("speaker_fallback_name") or "Guest Speaker")]
    speaking_heading = page.get_by_text("Who", exact=False).filter(
        has_text=re.compile(r"speaking", re.I)
    ).first
    try:
        await speaking_heading.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeoutError:
        pass
    await _fill_nucleus_speakers(page, speaker_names, selectors, timeout_ms, log_cb)
    await _click_continue(page, selectors, timeout_ms)


async def _step_wizard_date_time(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    log_cb("Setting sermon date and service time...")
    date_loc = await _find_first_locator(page, str(selectors["date_input"]), timeout_ms)
    if date_loc is None:
        raise RuntimeError(f"Date input not found ({selectors['date_input']})")
    date_type = (await date_loc.get_attribute("type") or "").lower()
    formatted_date = (
        job["sermon_date"] if date_type == "date" else format_date_nucleus(job["sermon_date"])
    )
    await date_loc.click()
    await date_loc.fill(formatted_date)

    time_loc = await _find_first_locator(page, str(selectors["time_input"]), 4000)
    if time_loc is not None:
        hh_mm, meridiem = format_time_nucleus(str(job.get("sermon_time") or "09:00"))
        time_type = (await time_loc.get_attribute("type") or "").lower()
        await time_loc.click()
        await time_loc.fill(str(job.get("sermon_time") or "09:00") if time_type == "time" else hh_mm)
        if time_type != "time":
            meridiem_btn = page.get_by_text(meridiem, exact=True).first
            await _click_if_visible(meridiem_btn, timeout_ms=1500)

    create_btn = await _find_first_locator(
        page,
        str(selectors.get("wizard_create_sermon_button", 'button:has-text("Create Sermon")')),
        timeout_ms,
    )
    if create_btn is None:
        raise RuntimeError("Could not find 'Create Sermon' button on Date & Time step.")
    await create_btn.click()
    await page.wait_for_timeout(1500)


async def _step_wizard_privacy(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    privacy_heading = page.get_by_text("Choose this sermon", exact=False).first
    try:
        await privacy_heading.wait_for(state="visible", timeout=8000)
    except PlaywrightTimeoutError:
        return
    privacy = str(job.get("nucleus_privacy") or "public").strip().capitalize()
    log_cb(f"Setting Nucleus privacy to '{privacy}'...")
    privacy_box = (
        page.locator("div, section, form")
        .filter(has=page.get_by_text(privacy, exact=True))
        .filter(has=page.locator('button:has-text("Continue")'))
        .last
    )
    if not await _is_visible_quick(privacy_box, timeout_ms=1200):
        card = page.get_by_text(privacy, exact=True).first
        await _click_if_visible(card, timeout_ms=3000)
        await page.wait_for_timeout(400)
    cont_scope = privacy_box if await _is_visible_quick(privacy_box) else None
    await _click_continue(page, selectors, timeout_ms, container=cont_scope)
    try:
        await privacy_heading.wait_for(state="hidden", timeout=6000)
    except PlaywrightTimeoutError:
        retry_btn = page.locator('button:has-text("Continue"):not([disabled]) >> visible=true').first
        if await _click_if_visible(retry_btn, timeout_ms=2000, force=True):
            await page.wait_for_timeout(1200)


async def _step_wizard_playlist(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    playlist_heading = page.get_by_text("Need to add it to a playlist", exact=False).first
    try:
        await playlist_heading.wait_for(state="visible", timeout=8000)
    except PlaywrightTimeoutError:
        return

    series_name = (job.get("playlist_name") or "").strip()
    if not series_name:
        log_cb("Skipping Nucleus playlist step (standalone sermon)...")
        nope = page.get_by_text("Nope, all good right now", exact=False).first
        await _click_if_visible(nope, timeout_ms=3000)
        await page.wait_for_timeout(500)
        cont = page.locator('button:has-text("Continue"):not([disabled]) >> visible=true').first
        await _click_if_visible(cont, timeout_ms=1500)
        return

    log_cb(f"Selecting Nucleus playlist '{series_name}'...")
    card_box = (
        page.locator("div, form, section")
        .filter(has_text="Yes, add it to a playlist")
        .filter(has=page.locator('button:has-text("Continue")'))
        .last
    )
    if not await _is_visible_quick(card_box, timeout_ms=1000):
        yes_card = page.get_by_text("Yes, add it to a playlist", exact=False).first
        await _click_if_visible(yes_card, timeout_ms=3000)
        await page.wait_for_timeout(400)
    if not await _is_visible_quick(card_box, timeout_ms=1000):
        card_box = (
            page.locator("div, form, section")
            .filter(has_text="Yes, add it to a playlist")
            .last
        )

    pl_field = (
        card_box.locator("div")
        .filter(has_text=re.compile(r"\bPLAYLIST\b", re.I))
        .filter(has_not_text=re.compile(r"\bPOSITION\b", re.I))
        .last
    )
    pl_trigger = pl_field.locator(
        '[class*="control" i], [class*="placeholder" i], select, [class*="select" i], [tabindex]'
    ).first
    pl_input = pl_field.locator('input[role="combobox"], input').first
    selected_ok = False
    clicked_dropdown = await _click_if_visible(pl_trigger, timeout_ms=2500, force=True)
    if not clicked_dropdown:
        clicked_dropdown = await _click_if_visible(pl_input, timeout_ms=1500, force=True)
    if not clicked_dropdown:
        fallback_dropdown = card_box.locator('[role="combobox"], select, input').first
        clicked_dropdown = await _click_if_visible(
            fallback_dropdown, timeout_ms=1500, force=True
        )
    if clicked_dropdown:
        await page.wait_for_timeout(350)
        try:
            await pl_input.wait_for(state="visible", timeout=500)
            await _focus_combobox_and_type(page, pl_input, series_name)
            await page.wait_for_timeout(350)
        except PlaywrightTimeoutError:
            pass
        role_opt = (
            page.locator('[role="option"], [id*="-option-"], [role="listbox"] > *')
            .filter(has_text=re.compile(re.escape(series_name), re.I))
            .first
        )
        selected_ok = await _click_if_visible(role_opt, timeout_ms=2000, force=True)
        if not selected_ok:
            menu_opt = (
                page.locator('[role="listbox"], [id*="-listbox"], [class*="menu" i]')
                .last.get_by_text(series_name, exact=False)
                .last
            )
            selected_ok = await _click_if_visible(menu_opt, timeout_ms=1200, force=True)

    if selected_ok:
        pos = str(job.get("nucleus_playlist_position") or "Add to Bottom").strip()
        if pos != "Add to Bottom":
            pos_trigger = card_box.get_by_text("Add to Bottom", exact=False).first
            if await _click_if_visible(pos_trigger, timeout_ms=1500, force=True):
                pos_role = (
                    page.locator('[role="option"], [id*="-option-"]')
                    .filter(has_text=re.compile(rf"^\s*{re.escape(pos)}\s*$", re.I))
                    .first
                )
                if not await _click_if_visible(pos_role, timeout_ms=1500, force=True):
                    pos_opt = (
                        page.locator('[role="listbox"], [id*="-listbox"], [class*="menu" i]')
                        .last.get_by_text(pos, exact=True)
                        .last
                    )
                    await _click_if_visible(pos_opt, timeout_ms=1500, force=True)
        await page.wait_for_timeout(450)
        await _click_continue(page, selectors, timeout_ms, container=card_box)
        try:
            await playlist_heading.wait_for(state="hidden", timeout=6000)
        except PlaywrightTimeoutError:
            retry_btn = card_box.locator(
                'button:has-text("Continue"):not([disabled])'
            ).last
            if await _click_if_visible(retry_btn, timeout_ms=2000, force=True):
                await page.wait_for_timeout(1500)
    else:
        log_cb(
            f"Playlist '{series_name}' not found on Nucleus; continuing without playlist..."
        )
        nope = page.get_by_text("Nope, all good right now", exact=False).first
        await _click_if_visible(nope, timeout_ms=2000, force=True)
        await page.wait_for_timeout(500)
        cont = page.locator('button:has-text("Continue"):not([disabled]) >> visible=true').first
        await _click_if_visible(cont, timeout_ms=1500, force=True)


async def _fill_wizard_steps_sequential(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    """Sequential wizard fallback when DOM evaluation is unavailable."""
    await _step_wizard_title(page, job, selectors, timeout_ms, log_cb)
    await _step_wizard_description(page, job, selectors, timeout_ms, log_cb)
    await _step_wizard_speakers(page, job, selectors, timeout_ms, log_cb)
    await _step_wizard_date_time(page, job, selectors, timeout_ms, log_cb)
    await _step_wizard_privacy(page, job, selectors, timeout_ms, log_cb)
    await _step_wizard_playlist(page, job, selectors, timeout_ms, log_cb)
    await _finish_remaining_setup_steps(page, selectors, timeout_ms, log_cb)


async def _fill_wizard_steps(
    page: Page,
    job: dict[str, Any],
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
    screenshot_dir: Path | None = None,
    screenshots: list[str] | None = None,
    settings: Settings | None = None,
) -> None:
    """Drive Nucleus Create Sermon & setup screens adaptively using live DOM screen reading."""
    screen_handlers: dict[
        str,
        Callable[
            [Page, dict[str, Any], dict[str, Any], int, Callable[[str], None]],
            Any,
        ],
    ] = {
        "title": _step_wizard_title,
        "description": _step_wizard_description,
        "speakers": _step_wizard_speakers,
        "date_time": _step_wizard_date_time,
        "privacy": _step_wizard_privacy,
        "playlist": _step_wizard_playlist,
    }
    attempts: dict[str, int] = {}

    for step_idx in range(14):
        snapshot = await _read_screen_snapshot(page)
        has_dom_data = any(
            (
                snapshot.get("headings"),
                snapshot.get("buttons"),
                snapshot.get("inputs"),
                snapshot.get("body_snippet"),
            )
        )
        if not has_dom_data and step_idx == 0:
            await _fill_wizard_steps_sequential(page, job, selectors, timeout_ms, log_cb)
            return

        screen = _classify_nucleus_screen(snapshot)
        if screen == "editor":
            log_cb("Reached Nucleus Sermon Info & Media editor.")
            return

        if screen in screen_handlers:
            attempts[screen] = attempts.get(screen, 0) + 1
            if attempts[screen] == 1:
                log_cb(f"Screen detected: {screen}")
                await screen_handlers[screen](page, job, selectors, timeout_ms, log_cb)
            elif attempts[screen] == 2:
                await _log_screen_read(
                    page,
                    log_cb,
                    prefix=f"Screen did not advance from '{screen}' — retrying...",
                )
                if screenshot_dir is not None:
                    try:
                        shot_name = await _capture_screenshot(
                            page, screenshot_dir, f"nucleus_stuck_{screen}.png"
                        )
                        if screenshots is not None and shot_name not in screenshots:
                            screenshots.append(shot_name)
                    except Exception:
                        pass
                recovered = await _try_vision_ai_recovery(
                    page,
                    f"Advance Nucleus wizard past the '{screen}' step",
                    log_cb,
                    settings=settings,
                )
                if not recovered:
                    await screen_handlers[screen](page, job, selectors, timeout_ms, log_cb)
                    cont = page.locator(
                        'button:has-text("Continue"):not([disabled]) >> visible=true'
                    ).first
                    await _click_if_visible(cont, timeout_ms=1000, force=True)
            else:
                await _log_screen_read(
                    page,
                    log_cb,
                    prefix=f"Still on '{screen}' after retries; continuing to remaining setup checks...",
                )
                break
        else:
            await _log_screen_read(
                page,
                log_cb,
                prefix="Unexpected Nucleus screen encountered — inspecting...",
            )
            if screenshot_dir is not None:
                try:
                    shot_name = await _capture_screenshot(
                        page, screenshot_dir, f"nucleus_unexpected_{step_idx}.png"
                    )
                    if screenshots is not None and shot_name not in screenshots:
                        screenshots.append(shot_name)
                except Exception:
                    pass
            recovered = await _try_vision_ai_recovery(
                page,
                f"Advance Nucleus setup wizard for sermon '{job.get('title', '')}' toward Sermon Info & Media editor",
                log_cb,
                settings=settings,
            )
            if not recovered:
                prog_sel = (
                    'button:has-text("Continue"):not([disabled]) >> visible=true, '
                    'button:has-text("Finish"):not([disabled]) >> visible=true, '
                    'button:has-text("Go to Sermon"):not([disabled]) >> visible=true, '
                    'a:has-text("Skip") >> visible=true, button:has-text("Skip") >> visible=true'
                )
                prog_btn = await _find_first_locator(page, prog_sel, timeout_ms=1800)
                if prog_btn is not None:
                    try:
                        await prog_btn.scroll_into_view_if_needed()
                    except Exception:
                        pass
                    await prog_btn.click(force=True)
                    await page.wait_for_timeout(1200)
                else:
                    break

        await page.wait_for_timeout(400)

    await _finish_remaining_setup_steps(page, selectors, timeout_ms, log_cb)
    if "/new" in str(getattr(page, "url", "") or "").lower():
        _, final_kind = await _log_screen_read(
            page, log_cb, prefix="Wizard still on /new:"
        )
        if final_kind != "editor":
            raise RuntimeError("Nucleus wizard did not advance past Create Sermon (/new).")


async def _finish_remaining_setup_steps(
    page: Page,
    selectors: dict[str, Any],
    timeout_ms: int,
    log_cb: Callable[[str], None],
) -> None:
    """Click through any remaining /setup wizard steps until Sermon Info & Media loads."""
    del selectors, timeout_ms
    for _ in range(4):
        media_heading = page.get_by_text("Media Sources", exact=False).first
        try:
            await media_heading.wait_for(state="visible", timeout=2500)
            return
        except PlaywrightTimeoutError:
            pass
        if "/setup" not in page.url.lower():
            return

        heading_text = ""
        try:
            h_loc = page.locator("h1, h2").first
            if await h_loc.is_visible():
                heading_text = (await h_loc.inner_text()).strip()
        except Exception:
            pass
        log_cb(
            f"Completing Nucleus setup step{f': {heading_text}' if heading_text else ''}..."
        )

        action_sel = (
            'button:has-text("Continue"):not([disabled]) >> visible=true, '
            'button:has-text("Finish"):not([disabled]) >> visible=true, '
            'button:has-text("Go to Sermon"):not([disabled]) >> visible=true, '
            'a:has-text("Skip") >> visible=true, button:has-text("Skip") >> visible=true'
        )
        btn = None
        for part in _split_selectors(action_sel):
            cand = page.locator(part).last
            try:
                await cand.wait_for(state="visible", timeout=1500)
                btn = cand
                break
            except PlaywrightTimeoutError:
                continue
        if btn is None:
            break
        try:
            await btn.scroll_into_view_if_needed()
        except Exception:
            pass
        await btn.click(force=True)
        await page.wait_for_timeout(1500)


async def _upload_via_button_or_input(
    page: Page,
    button_selector: str,
    input_selector: str,
    file_path: Path,
    timeout_ms: int,
) -> None:
    btn = await _find_first_locator(page, button_selector, timeout_ms=4000)
    if btn is not None:
        try:
            await btn.scroll_into_view_if_needed()
            async with page.expect_file_chooser(timeout=5000) as fc_info:
                await btn.click(force=True)
            chooser = await fc_info.value
            await chooser.set_files(str(file_path))
            return
        except PlaywrightTimeoutError:
            pass

    file_loc = await _find_first_locator(page, input_selector, timeout_ms, visible_only=False)
    if file_loc is None:
        ext_fallback = (
            'input[type="file"][accept*="image" i], input[type="file"][accept*="jpg" i], '
            'input[type="file"][accept*="jpeg" i], input[type="file"][accept*="png" i]'
            if "image" in input_selector.lower()
            else 'input[type="file"][accept*="audio" i], input[type="file"][accept*="m4a" i], input[type="file"][accept*="mp3" i]'
        )
        file_loc = await _find_first_locator(
            page, ext_fallback, timeout_ms=3000, visible_only=False
        )
    if file_loc is None:
        raise RuntimeError(f"File input not found ({input_selector})")
    await file_loc.set_input_files(str(file_path))


async def _fill_video_link(
    page: Page, youtube_url: str, selectors: dict[str, Any], timeout_ms: int
) -> None:
    """Fill the Video section's URL input (explicitly avoiding the Livestream section)."""
    video_section = (
        page.locator("section, div")
        .filter(has=page.get_by_text("VIDEO LINK", exact=False))
        .filter(has_not=page.get_by_text("LIVESTREAM", exact=False))
        .last
    )
    input_loc = await _find_first_locator(
        video_section,
        'input:not([placeholder*="livestream" i])',
        timeout_ms=4000,
    )
    if input_loc is None:
        input_loc = await _find_first_locator(
            page,
            str(selectors["youtube_url_input"]),
            timeout_ms=timeout_ms,
        )
    if input_loc is None:
        raise RuntimeError(f"Video URL input not found ({selectors['youtube_url_input']})")
    await input_loc.scroll_into_view_if_needed()
    await input_loc.fill(youtube_url)
    await input_loc.press("Tab")


async def _set_podcast_toggle(
    page: Page, include_in_podcast: bool, log_cb: Callable[[str], None]
) -> None:
    podcast_card = (
        page.locator("section, div")
        .filter(has_text=re.compile(r"Include in Podcast", re.I))
        .filter(has=page.locator('input[type="checkbox"], [role="switch"]'))
        .last
    )
    try:
        await podcast_card.wait_for(state="visible", timeout=3000)
    except PlaywrightTimeoutError:
        podcast_card = (
            page.locator("section, div")
            .filter(has_text=re.compile(r"Include in Podcast", re.I))
            .last
        )
        try:
            await podcast_card.wait_for(state="visible", timeout=2000)
        except PlaywrightTimeoutError:
            return

    toggle = podcast_card.locator('input[type="checkbox"], [role="switch"]').first
    try:
        await toggle.wait_for(state="attached", timeout=2000)
        tag = await toggle.evaluate("el => el.tagName.toLowerCase()")
        if tag == "input":
            current = await toggle.is_checked()
        else:
            current = (await toggle.get_attribute("aria-checked") or "").lower() == "true"
        if current != include_in_podcast:
            log_cb(f"Setting Include in Podcast -> {'ON' if include_in_podcast else 'OFF'}...")
            click_target = podcast_card.get_by_text("Include in Podcast", exact=False).first
            if not await _click_if_visible(click_target, timeout_ms=1500):
                await toggle.click(force=True)
    except PlaywrightTimeoutError:
        if include_in_podcast:
            await _click_if_visible(
                podcast_card.get_by_text("Include in Podcast", exact=False).first,
                timeout_ms=1500,
            )


async def _fill_scripture_rows(
    page: Page, scriptures: list[dict[str, Any]], log_cb: Callable[[str], None]
) -> None:
    valid_scriptures = [
        ref
        for ref in scriptures
        if str(ref.get("book") or "").strip() and str(ref.get("chapter") or "").strip()
    ]
    if not valid_scriptures:
        return

    scripture_card = (
        page.locator("section, div")
        .filter(has=page.get_by_text("Scripture", exact=True))
        .filter(has=page.get_by_text("Add Another", exact=False))
        .filter(has_not=page.get_by_text("Media Sources", exact=False))
        .last
    )
    try:
        await scripture_card.wait_for(state="visible", timeout=5000)
    except PlaywrightTimeoutError:
        log_cb("Nucleus Scripture section not found; skipping scriptures.")
        await _log_screen_read(page, log_cb, prefix="Scripture diagnostic:")
        return

    try:
        await scripture_card.scroll_into_view_if_needed()
    except Exception:
        pass

    num_inputs = scripture_card.locator(
        'input:not([role="combobox"]):not([type="hidden"]) >> visible=true'
    )

    for idx, ref in enumerate(valid_scriptures, start=1):
        version = str(ref.get("version") or "NIV").strip()
        book = str(ref.get("book") or "").strip()
        chapter = str(ref.get("chapter") or "").strip()
        verse = str(ref.get("verse") or "").strip()

        log_cb(
            f"Adding Scripture #{idx}: {version} {book} {chapter}"
            + (f":{verse}" if verse else "")
        )
        existing_inputs = await num_inputs.count()
        if existing_inputs < idx * 2:
            add_btn = scripture_card.locator(
                'button:has-text("+ Add Another"), [role="button"]:has-text("+ Add Another"), '
                'button:has-text("Add Another"), [role="button"]:has-text("Add Another")'
            ).last
            clicked_add = await _click_if_visible(add_btn, timeout_ms=2000, force=False)
            if not clicked_add:
                clicked_add = await _click_if_visible(add_btn, timeout_ms=2000, force=True)
            if not clicked_add:
                clicked_add = await _click_if_visible(
                    scripture_card.get_by_text("Add Another", exact=False).last,
                    timeout_ms=2000,
                    force=True,
                )
            if not clicked_add:
                log_cb("Could not click '+ Add Another' in Nucleus Scripture section.")
                await _log_screen_read(page, log_cb, prefix="Scripture diagnostic:")
                break
            try:
                await (
                    scripture_card.get_by_text("Choose version", exact=False)
                    .last.wait_for(state="visible", timeout=3000)
                )
            except PlaywrightTimeoutError:
                pass
            await page.wait_for_timeout(400)
            after_inputs = await num_inputs.count()
            if after_inputs == existing_inputs:
                if await _click_if_visible(
                    scripture_card.get_by_text("+ Add Another", exact=False).last,
                    timeout_ms=1500,
                    force=True,
                ):
                    await page.wait_for_timeout(500)
                    after_inputs = await num_inputs.count()
            log_cb(
                f"Scripture #{idx}: clicked '+ Add Another' "
                f"(visible inputs: {existing_inputs} -> {after_inputs})"
            )

        ver_ok = await _select_dropdown_option(
            page, scripture_card, "Choose version", version, match_prefix_colon=True
        )
        if not ver_ok:
            log_cb(f"Could not select Scripture #{idx} version '{version}'.")
            await _log_screen_read(page, log_cb, prefix="Scripture diagnostic:")
        await page.wait_for_timeout(350)

        book_ok = await _select_dropdown_option(
            page, scripture_card, "Choose book", book, match_prefix_colon=False
        )
        if not book_ok:
            log_cb(f"Could not select Scripture #{idx} book '{book}'.")
            await _log_screen_read(page, log_cb, prefix="Scripture diagnostic:")
        await page.wait_for_timeout(250)

        # Chapter & Verse inputs in the newly added last row
        count = await num_inputs.count()
        if count < 2:
            log_cb(f"Scripture #{idx}: expected Chapter/Verse inputs, found {count}.")
            await _log_screen_read(page, log_cb, prefix="Scripture diagnostic:")
            continue

        chap_loc = num_inputs.nth(count - 2)
        verse_loc = num_inputs.nth(count - 1)
        chap_type = await chap_loc.get_attribute("type") or "text"
        filled_chap = _normalize_verse_for_input(chapter, chap_type)
        if filled_chap:
            await chap_loc.click(force=True)
            await chap_loc.fill(filled_chap)
            await chap_loc.press("Tab")
        filled_verse = ""
        if verse:
            verse_type = await verse_loc.get_attribute("type") or "text"
            filled_verse = _normalize_verse_for_input(verse, verse_type)
            if filled_verse:
                await verse_loc.click(force=True)
                await verse_loc.fill(filled_verse)
                await verse_loc.press("Tab")
        log_cb(
            f"Scripture #{idx} filled -> version_ok={ver_ok}, book_ok={book_ok}, "
            f"chapter='{filled_chap}', verse='{filled_verse}'"
        )

    await page.wait_for_timeout(700)


async def _fill_topics(
    page: Page, topics: list[str], log_cb: Callable[[str], None]
) -> None:
    if not topics:
        return
    topics_card = (
        page.locator("section, div")
        .filter(has=page.get_by_text("Topics", exact=True))
        .filter(has=page.locator('input, [role="combobox"], [class*="control" i]'))
        .last
    )
    try:
        await topics_card.wait_for(state="visible", timeout=3000)
    except PlaywrightTimeoutError:
        return

    try:
        await topics_card.scroll_into_view_if_needed()
    except Exception:
        pass
    await _click_if_visible(
        topics_card.locator('[class*="control" i], [role="combobox"], input').first,
        timeout_ms=2000,
        force=True,
    )
    await page.wait_for_timeout(300)
    input_loc = await _find_first_locator(
        topics_card, 'input[type="text"], input[role="combobox"], input', timeout_ms=2000
    )
    for topic in topics:
        log_cb(f"Adding Nucleus topic '{topic}'...")
        await _focus_combobox_and_type(page, input_loc, topic)
        await page.wait_for_timeout(350)
        role_opt = (
            page.locator('[role="option"], [id*="-option-"]')
            .filter(has_text=re.compile(rf"^\s*{re.escape(topic)}\s*$", re.I))
            .first
        )
        clicked_topic = await _click_if_visible(role_opt, timeout_ms=800, force=True)
        if not clicked_topic:
            opt = page.get_by_text(topic, exact=True).last
            clicked_topic = await _click_if_visible(opt, timeout_ms=800, force=True)
        if not clicked_topic:
            await page.keyboard.press("Enter")
        await page.wait_for_timeout(250)


async def _find_last_visible_locator(
    page: Page, selector_csv: str, timeout_ms: int = 10000
) -> Locator | None:
    """Try comma-separated selectors and return the last visible match."""
    selectors = _split_selectors(selector_csv)
    per_try = max(1200, timeout_ms // max(1, len(selectors)))
    for sel in selectors:
        visible_sel = (
            sel if ("visible=true" in sel or ":visible" in sel) else f"{sel} >> visible=true"
        )
        loc = page.locator(visible_sel).last
        try:
            await loc.wait_for(state="visible", timeout=per_try)
            return loc
        except PlaywrightTimeoutError:
            continue
    return None


async def _wait_for_editor_autosave(
    page: Page, log_cb: Callable[[str], None]
) -> None:
    """Give Nucleus auto-save debounce and background PATCH request time to finish."""
    await page.wait_for_timeout(1500)
    saving_loc = page.get_by_text(re.compile(r"\bSaving\b", re.I)).first
    try:
        await saving_loc.wait_for(state="visible", timeout=1000)
        log_cb("Waiting for Nucleus auto-save to finish...")
        await saving_loc.wait_for(state="hidden", timeout=6000)
    except PlaywrightTimeoutError:
        pass
    try:
        await page.wait_for_load_state("networkidle", timeout=4000)
    except PlaywrightTimeoutError:
        pass
    await page.wait_for_timeout(500)


async def publish_sermon(
    job: dict[str, Any],
    audio_path: Path,
    thumbnail_path: Path | None,
    log_cb: Callable[[str], None],
    screenshot_dir: Path,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Publish a sermon to Nucleus via Playwright headless Chromium."""
    cfg = settings or get_settings()
    email, password = _require_nucleus_creds(cfg)
    selectors = load_nucleus_selectors(cfg)
    timeout_ms = int(selectors.get("step_timeout_ms", 20000))
    upload_timeout_ms = int(selectors.get("upload_timeout_ms", 180000))
    screenshots: list[str] = []

    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file missing for Nucleus upload: {audio_path}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        try:
            log_cb("Logging into Nucleus...")
            await _login_nucleus(page, selectors, email, password, timeout_ms, cfg)

            log_cb("Opening Nucleus Create Sermon wizard...")
            await _open_create_sermon(page, selectors, timeout_ms)

            await _fill_wizard_steps(
                page,
                job,
                selectors,
                timeout_ms,
                log_cb,
                screenshot_dir=screenshot_dir,
                screenshots=screenshots,
                settings=cfg,
            )

            # Main "Sermon Info & Media" editor
            editor_ready = page.get_by_text("Media Sources", exact=False).first
            try:
                await editor_ready.wait_for(state="visible", timeout=timeout_ms)
            except PlaywrightTimeoutError:
                if "/setup" in page.url.lower():
                    raise RuntimeError(
                        "Nucleus wizard did not finish /setup to reach Sermon Info & Media."
                    )

            if thumbnail_path and thumbnail_path.is_file():
                log_cb(f"Uploading thumbnail ({thumbnail_path.name}) to Nucleus...")
                await _upload_via_button_or_input(
                    page,
                    str(selectors.get("add_image_button", 'button:has-text("Add Image")')),
                    str(selectors["thumbnail_file_input"]),
                    thumbnail_path,
                    timeout_ms,
                )
                await page.wait_for_timeout(1500)

            log_cb(f"Attaching YouTube video URL ({job['youtube_url']})...")
            await _fill_video_link(page, job["youtube_url"], selectors, timeout_ms)

            log_cb(f"Uploading audio file ({audio_path.name}) to Nucleus...")
            await _upload_via_button_or_input(
                page,
                str(selectors.get("add_audio_button", 'button:has-text("Add Audio")')),
                str(selectors["audio_file_input"]),
                audio_path,
                timeout_ms,
            )
            await _wait_for_upload_and_settle(page, upload_timeout_ms, log_cb)

            await _set_podcast_toggle(
                page, bool(job.get("nucleus_include_in_podcast", True)), log_cb
            )

            scriptures = job.get("scriptures") or []
            if isinstance(scriptures, list) and scriptures:
                await _fill_scripture_rows(page, scriptures, log_cb)

            topics = job.get("topics") or []
            if isinstance(topics, list) and topics:
                await _fill_topics(page, [str(t) for t in topics], log_cb)

            await _wait_for_editor_autosave(page, log_cb)
            editor_shot = await _capture_screenshot(
                page, screenshot_dir, "nucleus_editor_before_publish.png"
            )
            screenshots.append(editor_shot)

            log_cb("Publishing sermon on Nucleus...")
            pre_publish_url = page.url
            publish_loc = await _find_last_visible_locator(
                page, str(selectors["publish_button"]), timeout_ms
            )
            if publish_loc is None:
                raise RuntimeError(
                    f"Publish button not found ({selectors['publish_button']})"
                )
            await publish_loc.click()

            confirm_loc = await _find_first_locator(
                page, str(selectors.get("publish_confirm_button", "")), timeout_ms=6000
            )
            if confirm_loc is not None:
                await confirm_loc.click()

            await _wait_for_upload_and_settle(
                page, upload_timeout_ms, log_cb, prior_url=pre_publish_url
            )
            shots_final = await _capture_screenshot(
                page, screenshot_dir, "nucleus_published.png"
            )
            screenshots.append(shots_final)
            log_cb(f"Nucleus publish completed at {page.url}")

            return {
                "sermon_url": page.url,
                "screenshots": screenshots,
            }
        except Exception as exc:
            try:
                await _log_screen_read(page, log_cb, prefix="Failure screen context:")
            except Exception:
                pass
            err_shot = await _capture_screenshot(page, screenshot_dir, "nucleus_error.png")
            screenshots.append(err_shot)
            raise RuntimeError(
                f"Nucleus automation failed at {page.url}: {exc}"
            ) from exc
        finally:
            await context.close()
            await browser.close()
