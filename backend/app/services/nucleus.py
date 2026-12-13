from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable

from playwright.async_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, async_playwright

from app.config import Settings, get_settings
from app.database import get_setting

LEGACY_LOGIN_URL = "https://app.nucleus.church/login"
DEFAULT_LOGIN_URL = "https://app.nucleus.church/accounts/sign-in"

DEFAULT_NUCLEUS_SELECTORS: dict[str, Any] = {
    "login_url": DEFAULT_LOGIN_URL,
    "sermons_url": "https://app.nucleus.church/sermons",
    "email_input": 'input[type="email"], input[name="email"], input[placeholder*="email" i]',
    "password_input": 'input[type="password"], input[name="password"]',
    "login_submit": 'button[type="submit"], button:has-text("Log in"), button:has-text("Sign in")',
    "post_login_wait_ms": 4000,
    "sermons_nav_link": 'a[href*="sermon" i], a:has-text("Sermons")',
    "create_sermon_button": 'button:has-text("Create Sermon"), a:has-text("Create Sermon"), button:has-text("New Sermon"), button:has-text("Add Sermon")',
    "title_input": 'input[name="title"], input[placeholder*="title" i], input[aria-label*="title" i]',
    "date_input": 'input[type="date"], input[name*="date" i], input[placeholder*="date" i]',
    "speaker_trigger": 'button[aria-label*="speaker" i], [data-testid*="speaker"], select[name*="speaker" i], input[placeholder*="speaker" i]',
    "speaker_search_input": 'input[placeholder*="speaker" i], input[placeholder*="search" i]',
    "speaker_create_button": 'button:has-text("Create"), button:has-text("Add")',
    "speaker_fallback_name": "Guest Speaker",
    "series_trigger": 'button[aria-label*="series" i], [data-testid*="series"], select[name*="series" i], input[placeholder*="series" i]',
    "series_search_input": 'input[placeholder*="series" i], input[placeholder*="search" i]',
    "series_create_button": 'button:has-text("Create"), button:has-text("Add")',
    "description_input": 'textarea[name*="description" i], textarea[placeholder*="description" i], [contenteditable="true"]',
    "scripture_input": 'input[name*="scripture" i], input[placeholder*="scripture" i], input[name*="passage" i]',
    "youtube_url_input": 'input[name*="video" i], input[name*="youtube" i], input[placeholder*="youtube" i], input[placeholder*="url" i]',
    "audio_file_input": 'input[type="file"][accept*="audio" i], input[type="file"]:not([accept*="image" i])',
    "thumbnail_file_input": 'input[type="file"][accept*="image" i]',
    "publish_button": 'button:has-text("Publish"), button:has-text("Save & Publish"), button[type="submit"]',
    "publish_confirm_button": 'button:has-text("Confirm"), button:has-text("Publish Now")',
    "step_timeout_ms": 20000,
    "upload_timeout_ms": 180000,
}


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
    page: Page, selector_csv: str, timeout_ms: int = 10000, visible_only: bool = True
) -> Locator | None:
    """Try comma-separated Playwright selectors in order and return the first match."""
    selectors = _split_selectors(selector_csv)
    per_try = max(1500, timeout_ms // max(1, len(selectors)))
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            state = "visible" if visible_only else "attached"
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

    email_loc = await _find_first_locator(page, str(selectors["email_input"]), timeout_ms)
    if email_loc is None:
        raise RuntimeError(f"Could not locate Nucleus email input ({selectors['email_input']})")
    await email_loc.fill(email)

    pass_loc = await _find_first_locator(page, str(selectors["password_input"]), timeout_ms)
    if pass_loc is None:
        raise RuntimeError(f"Could not locate Nucleus password input ({selectors['password_input']})")
    await pass_loc.fill(password)

    submit_loc = await _find_first_locator(page, str(selectors["login_submit"]), timeout_ms)
    if submit_loc is None:
        raise RuntimeError(f"Could not locate Nucleus login submit button ({selectors['login_submit']})")
    await submit_loc.click()
    await page.wait_for_timeout(int(selectors.get("post_login_wait_ms", 4000)))

    # Check if still on login page with visible password input
    if any(tok in page.url.lower() for tok in ("login", "sign-in", "signin")):
        still_login = await _find_first_locator(
            page, str(selectors["password_input"]), timeout_ms=2000
        )
        if still_login is not None:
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


async def _select_or_create_dropdown_value(
    page: Page,
    trigger_selector: str,
    search_selector: str,
    create_selector: str,
    desired_value: str,
    fallback_value: str | None,
    timeout_ms: int,
) -> str:
    """Select an option in a native <select> or custom combobox, creating or falling back if needed."""
    trigger = await _find_first_locator(page, trigger_selector, timeout_ms=5000)
    if trigger is None:
        raise RuntimeError(f"Dropdown trigger not found: {trigger_selector}")

    tag_name = await trigger.evaluate("el => el.tagName.toLowerCase()")
    if tag_name == "select":
        options = await trigger.evaluate(
            "el => Array.from(el.options).map(o => ({value: o.value, label: o.text.trim()}))"
        )
        for opt in options:
            if opt["label"].lower() == desired_value.lower():
                await trigger.select_option(value=opt["value"])
                return opt["label"]
        if fallback_value:
            for opt in options:
                if opt["label"].lower() == fallback_value.lower():
                    await trigger.select_option(value=opt["value"])
                    return opt["label"]
        raise RuntimeError(f"Option '{desired_value}' not present in <select>")

    await trigger.click()
    await page.wait_for_timeout(500)

    search_loc = await _find_first_locator(page, search_selector, timeout_ms=2500)
    if search_loc is not None:
        await search_loc.fill(desired_value)
        await page.wait_for_timeout(500)

    exact_opt = page.get_by_text(desired_value, exact=False).first
    try:
        await exact_opt.wait_for(state="visible", timeout=2500)
        await exact_opt.click()
        return desired_value
    except PlaywrightTimeoutError:
        pass

    create_btn = await _find_first_locator(page, create_selector, timeout_ms=2000)
    if create_btn is not None:
        await create_btn.click()
        await page.wait_for_timeout(500)
        return desired_value

    if fallback_value:
        if search_loc is not None:
            await search_loc.fill(fallback_value)
            await page.wait_for_timeout(400)
        fb_opt = page.get_by_text(fallback_value, exact=False).first
        try:
            await fb_opt.wait_for(state="visible", timeout=2500)
            await fb_opt.click()
            return fallback_value
        except PlaywrightTimeoutError:
            pass

    raise RuntimeError(f"Could not select or create '{desired_value}'")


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

            log_cb("Navigating to Nucleus Create Sermon form...")
            await _open_create_sermon(page, selectors, timeout_ms)

            log_cb("Filling sermon title and date...")
            title_loc = await _find_first_locator(page, str(selectors["title_input"]), timeout_ms)
            if title_loc is None:
                raise RuntimeError(f"Title input not found ({selectors['title_input']})")
            await title_loc.fill(job["title"])

            date_loc = await _find_first_locator(page, str(selectors["date_input"]), 5000)
            if date_loc is not None:
                await date_loc.fill(job["sermon_date"])

            log_cb(f"Setting speaker '{job['speaker_name']}'...")
            fallback = str(selectors.get("speaker_fallback_name") or "Guest Speaker")
            chosen_speaker = await _select_or_create_dropdown_value(
                page=page,
                trigger_selector=str(selectors["speaker_trigger"]),
                search_selector=str(selectors["speaker_search_input"]),
                create_selector=str(selectors["speaker_create_button"]),
                desired_value=job["speaker_name"],
                fallback_value=fallback if job.get("is_guest_speaker") else None,
                timeout_ms=timeout_ms,
            )
            log_cb(f"Nucleus speaker selected: {chosen_speaker}")

            series_name = (job.get("playlist_name") or "").strip()
            if series_name:
                log_cb(f"Setting series '{series_name}'...")
                await _select_or_create_dropdown_value(
                    page=page,
                    trigger_selector=str(selectors["series_trigger"]),
                    search_selector=str(selectors["series_search_input"]),
                    create_selector=str(selectors["series_create_button"]),
                    desired_value=series_name,
                    fallback_value=None,
                    timeout_ms=timeout_ms,
                )

            desc_text = (job.get("description") or "").strip()
            scripture_text = (job.get("scripture") or "").strip()
            scripture_loc = await _find_first_locator(
                page, str(selectors.get("scripture_input", "")), 4000
            )
            if scripture_loc is not None and scripture_text:
                await scripture_loc.fill(scripture_text)
            elif scripture_text:
                desc_text = (
                    f"{desc_text}\n\nKey Scripture: {scripture_text}".strip()
                )

            if desc_text:
                desc_loc = await _find_first_locator(
                    page, str(selectors["description_input"]), 5000
                )
                if desc_loc is not None:
                    await desc_loc.fill(desc_text)

            log_cb(f"Attaching YouTube video URL ({job['youtube_url']})...")
            yt_loc = await _find_first_locator(
                page, str(selectors["youtube_url_input"]), timeout_ms
            )
            if yt_loc is None:
                raise RuntimeError(
                    f"YouTube URL input not found ({selectors['youtube_url_input']})"
                )
            await yt_loc.fill(job["youtube_url"])

            log_cb(f"Uploading audio file ({audio_path.name}) to Nucleus...")
            audio_loc = await _find_first_locator(
                page, str(selectors["audio_file_input"]), timeout_ms, visible_only=False
            )
            if audio_loc is None:
                raise RuntimeError(
                    f"Audio file input not found ({selectors['audio_file_input']})"
                )
            await audio_loc.set_input_files(str(audio_path))
            await _wait_for_upload_and_settle(page, upload_timeout_ms, log_cb)

            if thumbnail_path and thumbnail_path.is_file():
                log_cb(f"Uploading thumbnail ({thumbnail_path.name}) to Nucleus...")
                thumb_loc = await _find_first_locator(
                    page,
                    str(selectors["thumbnail_file_input"]),
                    timeout_ms=6000,
                    visible_only=False,
                )
                if thumb_loc is None:
                    raise RuntimeError(
                        f"Thumbnail file input not found ({selectors['thumbnail_file_input']})"
                    )
                await thumb_loc.set_input_files(str(thumbnail_path))
                await page.wait_for_timeout(1500)

            log_cb("Publishing sermon on Nucleus...")
            pre_publish_url = page.url
            publish_loc = await _find_first_locator(
                page, str(selectors["publish_button"]), timeout_ms
            )
            if publish_loc is None:
                raise RuntimeError(
                    f"Publish button not found ({selectors['publish_button']})"
                )
            await publish_loc.click()

            confirm_loc = await _find_first_locator(
                page, str(selectors.get("publish_confirm_button", "")), timeout_ms=3000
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
            err_shot = await _capture_screenshot(page, screenshot_dir, "nucleus_error.png")
            screenshots.append(err_shot)
            raise RuntimeError(
                f"Nucleus automation failed at {page.url}: {exc}"
            ) from exc
        finally:
            await context.close()
            await browser.close()
