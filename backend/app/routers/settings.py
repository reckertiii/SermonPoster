from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from app.config import get_settings
from app.database import get_all_settings_masked, get_setting, set_setting
from app.models import AdminSettingsResponse, AdminSettingsUpdate, PublicSettingsResponse
from app.security import AuthenticatedUser, get_current_user, require_admin
from app.services import nucleus
from app.template_engine import DEFAULT_CHURCH_NAME, DEFAULT_FOOTER_TEMPLATE, most_recent_sunday

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/public", response_model=PublicSettingsResponse)
def get_public_settings(
    _user: AuthenticatedUser = Depends(get_current_user),
) -> PublicSettingsResponse:
    cfg = get_settings()
    church_name = get_setting("church_name", cfg) or DEFAULT_CHURCH_NAME
    footer_template = get_setting("footer_template", cfg) or DEFAULT_FOOTER_TEMPLATE
    vis = get_setting("youtube_default_visibility", cfg) or "private"
    if vis not in ("private", "unlisted", "public"):
        vis = "private"
    return PublicSettingsResponse(
        church_name=church_name,
        footer_template=footer_template,
        youtube_default_visibility=vis,  # type: ignore[arg-type]
        default_sermon_date=most_recent_sunday(),
    )


@router.get("", response_model=AdminSettingsResponse)
def get_admin_settings(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> AdminSettingsResponse:
    cfg = get_settings()
    return AdminSettingsResponse(**get_all_settings_masked(cfg))


@router.put("", response_model=AdminSettingsResponse)
def update_admin_settings(
    payload: AdminSettingsUpdate,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> AdminSettingsResponse:
    cfg = get_settings()
    if payload.church_name is not None:
        set_setting("church_name", payload.church_name.strip(), is_encrypted=False, settings=cfg)
    if payload.footer_template is not None:
        set_setting("footer_template", payload.footer_template, is_encrypted=False, settings=cfg)
    if payload.youtube_default_visibility is not None:
        set_setting(
            "youtube_default_visibility",
            payload.youtube_default_visibility,
            is_encrypted=False,
            settings=cfg,
        )
    if payload.nucleus_url is not None:
        set_setting("nucleus_url", payload.nucleus_url.strip(), is_encrypted=False, settings=cfg)
    if payload.nucleus_email is not None:
        set_setting("nucleus_email", payload.nucleus_email.strip(), is_encrypted=False, settings=cfg)
    if payload.nucleus_password is not None and payload.nucleus_password != "":
        set_setting(
            "nucleus_password", payload.nucleus_password, is_encrypted=True, settings=cfg
        )
    if payload.youtube_client_id is not None:
        set_setting(
            "youtube_client_id", payload.youtube_client_id.strip(), is_encrypted=False, settings=cfg
        )
    if payload.youtube_client_secret is not None and payload.youtube_client_secret != "":
        set_setting(
            "youtube_client_secret",
            payload.youtube_client_secret.strip(),
            is_encrypted=True,
            settings=cfg,
        )
    return AdminSettingsResponse(**get_all_settings_masked(cfg))


@router.get("/nucleus-selectors")
def get_nucleus_selectors(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    return nucleus.load_nucleus_selectors(get_settings())


@router.put("/nucleus-selectors")
def update_nucleus_selectors(
    payload: dict[str, Any],
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    return nucleus.save_nucleus_selectors(payload, get_settings())


@router.post("/nucleus/test")
async def test_nucleus_login(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    try:
        return await nucleus.test_connection(cfg.debug_dir / "admin", settings=cfg)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/nucleus/inspect")
async def inspect_nucleus_form(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    try:
        return await nucleus.inspect_sermon_form(cfg.debug_dir / "admin", settings=cfg)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/debug-screenshots/{filename}")
def get_admin_debug_screenshot(
    filename: str,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> FileResponse:
    cfg = get_settings()
    admin_debug = (cfg.debug_dir / "admin").resolve()
    candidate = (admin_debug / Path(filename).name).resolve()
    if not candidate.is_relative_to(admin_debug) or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(str(candidate), media_type="image/png")
