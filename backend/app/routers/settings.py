from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.config import get_settings
from app.database import get_all_settings_masked, get_setting, set_setting
from app.models import (
    AdminSettingsResponse,
    AdminSettingsUpdate,
    AiVisionTestRequest,
    PublicSettingsResponse,
    SmbConnectionRequest,
    SmbMkdirRequest,
    StorageMkdirRequest,
)
from app.security import AuthenticatedUser, get_current_user, require_admin
from app.services import nucleus, smb_storage, storage, vision_ai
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
    nuc_priv = (get_setting("nucleus_default_privacy", cfg) or "public").strip().lower()
    if nuc_priv not in ("public", "hidden", "private"):
        nuc_priv = "public"
    nuc_time = (get_setting("nucleus_default_service_time", cfg) or "09:00").strip() or "09:00"
    nuc_ver = (get_setting("nucleus_default_bible_version", cfg) or "NIV").strip() or "NIV"
    nuc_pos = (
        get_setting("nucleus_default_playlist_position", cfg) or "Add to Bottom"
    ).strip()
    if nuc_pos not in ("Add to Bottom", "Add to Top"):
        nuc_pos = "Add to Bottom"
    nuc_pod = (
        get_setting("nucleus_include_in_podcast_default", cfg) or "true"
    ).strip().lower() != "false"
    return PublicSettingsResponse(
        church_name=church_name,
        footer_template=footer_template,
        youtube_default_visibility=vis,  # type: ignore[arg-type]
        default_sermon_date=most_recent_sunday(),
        nucleus_default_privacy=nuc_priv,  # type: ignore[arg-type]
        nucleus_default_service_time=nuc_time,
        nucleus_default_bible_version=nuc_ver,
        nucleus_default_playlist_position=nuc_pos,  # type: ignore[arg-type]
        nucleus_include_in_podcast_default=nuc_pod,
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
        clean_nucleus_url = payload.nucleus_url.strip()
        set_setting("nucleus_url", clean_nucleus_url, is_encrypted=False, settings=cfg)
        if clean_nucleus_url:
            current_sel = nucleus.load_nucleus_selectors(cfg)
            current_sel["login_url"] = clean_nucleus_url
            nucleus.save_nucleus_selectors(current_sel, cfg)
    if payload.nucleus_email is not None:
        set_setting("nucleus_email", payload.nucleus_email.strip(), is_encrypted=False, settings=cfg)
    if payload.nucleus_password is not None and payload.nucleus_password != "":
        set_setting(
            "nucleus_password", payload.nucleus_password, is_encrypted=True, settings=cfg
        )
    if payload.nucleus_default_privacy is not None:
        set_setting(
            "nucleus_default_privacy",
            payload.nucleus_default_privacy,
            is_encrypted=False,
            settings=cfg,
        )
    if payload.nucleus_default_service_time is not None:
        hh_str, mm_str = payload.nucleus_default_service_time.split(":", 1)
        if not (0 <= int(hh_str) <= 23 and 0 <= int(mm_str) <= 59):
            raise HTTPException(status_code=400, detail="Invalid service time (must be HH:MM).")
        set_setting(
            "nucleus_default_service_time",
            payload.nucleus_default_service_time,
            is_encrypted=False,
            settings=cfg,
        )
    if payload.nucleus_default_bible_version is not None:
        set_setting(
            "nucleus_default_bible_version",
            payload.nucleus_default_bible_version.strip() or "NIV",
            is_encrypted=False,
            settings=cfg,
        )
    if payload.nucleus_default_playlist_position is not None:
        set_setting(
            "nucleus_default_playlist_position",
            payload.nucleus_default_playlist_position,
            is_encrypted=False,
            settings=cfg,
        )
    if payload.nucleus_include_in_podcast_default is not None:
        set_setting(
            "nucleus_include_in_podcast_default",
            "true" if payload.nucleus_include_in_podcast_default else "false",
            is_encrypted=False,
            settings=cfg,
        )
    if payload.ai_vision_enabled is not None:
        set_setting(
            "ai_vision_enabled",
            "true" if payload.ai_vision_enabled else "false",
            is_encrypted=False,
            settings=cfg,
        )
    if payload.ai_vision_provider is not None:
        set_setting(
            "ai_vision_provider",
            payload.ai_vision_provider,
            is_encrypted=False,
            settings=cfg,
        )
    if payload.ai_vision_base_url is not None:
        set_setting(
            "ai_vision_base_url",
            payload.ai_vision_base_url.strip(),
            is_encrypted=False,
            settings=cfg,
        )
    if payload.ai_vision_model is not None:
        set_setting(
            "ai_vision_model",
            payload.ai_vision_model.strip() or "qwen2.5vl:7b",
            is_encrypted=False,
            settings=cfg,
        )
    if payload.ai_vision_api_key is not None and payload.ai_vision_api_key != "":
        set_setting(
            "ai_vision_api_key",
            payload.ai_vision_api_key.strip(),
            is_encrypted=True,
            settings=cfg,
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
    if payload.incoming_dir is not None:
        raw_inc = payload.incoming_dir.strip()
        if not raw_inc:
            set_setting("incoming_dir", "", is_encrypted=False, settings=cfg)
        else:
            try:
                resolved_inc = storage.validate_storage_dir(raw_inc, cfg)
                resolved_inc.mkdir(parents=True, exist_ok=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            set_setting("incoming_dir", str(resolved_inc), is_encrypted=False, settings=cfg)
    for dir_key in (
        "archive_dir",
        "archive_video_dir",
        "archive_audio_dir",
        "archive_thumbnail_dir",
    ):
        raw_arch = getattr(payload, dir_key, None)
        if raw_arch is not None:
            raw_clean = raw_arch.strip()
            if not raw_clean:
                set_setting(dir_key, "", is_encrypted=False, settings=cfg)
            else:
                try:
                    resolved_arch = storage.validate_storage_dir(raw_clean, cfg)
                    resolved_arch.mkdir(parents=True, exist_ok=True)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                set_setting(dir_key, str(resolved_arch), is_encrypted=False, settings=cfg)

    for prefix in ("incoming", "archive"):
        stype = getattr(payload, f"{prefix}_storage_type", None)
        if stype is not None:
            set_setting(f"{prefix}_storage_type", stype, is_encrypted=False, settings=cfg)

        host = getattr(payload, f"{prefix}_smb_host", None)
        if host is not None:
            set_setting(f"{prefix}_smb_host", host.strip(), is_encrypted=False, settings=cfg)

        port_raw = getattr(payload, f"{prefix}_smb_port", None)
        if port_raw is not None:
            clean_port = port_raw.strip() or "445"
            try:
                port_num = int(clean_port)
                if not 1 <= port_num <= 65535:
                    raise ValueError
            except ValueError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid {prefix} SMB port '{port_raw}'. Must be 1-65535.",
                ) from exc
            set_setting(f"{prefix}_smb_port", str(port_num), is_encrypted=False, settings=cfg)

        share = getattr(payload, f"{prefix}_smb_share", None)
        if share is not None:
            set_setting(
                f"{prefix}_smb_share",
                share.strip().strip("/\\"),
                is_encrypted=False,
                settings=cfg,
            )

        smb_path = getattr(payload, f"{prefix}_smb_path", None)
        if smb_path is not None:
            try:
                norm_path = smb_storage.normalize_smb_subpath(smb_path)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            set_setting(f"{prefix}_smb_path", norm_path, is_encrypted=False, settings=cfg)

        if prefix == "archive":
            for sub_key in (
                "archive_video_smb_path",
                "archive_audio_smb_path",
                "archive_thumbnail_smb_path",
            ):
                sub_val = getattr(payload, sub_key, None)
                if sub_val is not None:
                    try:
                        norm_sub = smb_storage.normalize_smb_subpath(sub_val)
                    except ValueError as exc:
                        raise HTTPException(status_code=400, detail=str(exc)) from exc
                    set_setting(sub_key, norm_sub, is_encrypted=False, settings=cfg)

        smb_user = getattr(payload, f"{prefix}_smb_username", None)
        if smb_user is not None:
            set_setting(
                f"{prefix}_smb_username", smb_user.strip(), is_encrypted=False, settings=cfg
            )

        smb_pass = getattr(payload, f"{prefix}_smb_password", None)
        if smb_pass is not None and smb_pass != "":
            set_setting(f"{prefix}_smb_password", smb_pass, is_encrypted=True, settings=cfg)

        smb_dom = getattr(payload, f"{prefix}_smb_domain", None)
        if smb_dom is not None:
            set_setting(f"{prefix}_smb_domain", smb_dom.strip(), is_encrypted=False, settings=cfg)

    return AdminSettingsResponse(**get_all_settings_masked(cfg))


@router.get("/storage/roots")
def get_storage_roots(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    masked = get_all_settings_masked(cfg)
    return {
        "roots": storage.list_storage_roots(cfg),
        "incoming_dir": masked["incoming_dir"],
        "archive_dir": masked["archive_dir"],
        "archive_video_dir": masked["archive_video_dir"],
        "archive_audio_dir": masked["archive_audio_dir"],
        "archive_thumbnail_dir": masked["archive_thumbnail_dir"],
        "effective_incoming_dir": masked["effective_incoming_dir"],
        "effective_archive_dir": masked["effective_archive_dir"],
        "effective_archive_video_dir": masked["effective_archive_video_dir"],
        "effective_archive_audio_dir": masked["effective_archive_audio_dir"],
        "effective_archive_thumbnail_dir": masked["effective_archive_thumbnail_dir"],
        "storage_root_dir": masked["storage_root_dir"],
        "incoming_storage_type": masked["incoming_storage_type"],
        "archive_storage_type": masked["archive_storage_type"],
    }


@router.post("/storage/smb/test")
async def test_smb_storage(
    payload: SmbConnectionRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    try:
        smb_cfg = smb_storage.resolve_smb_config_from_request(payload, cfg)
        return await asyncio.to_thread(smb_storage.test_connection, smb_cfg)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/storage/smb/browse")
async def browse_smb_storage(
    payload: SmbConnectionRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    try:
        smb_cfg = smb_storage.resolve_smb_config_from_request(payload, cfg)
        return await asyncio.to_thread(smb_storage.browse_dir, smb_cfg, smb_cfg.subpath)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/storage/smb/mkdir", status_code=201)
async def create_smb_folder(
    payload: SmbMkdirRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, str]:
    cfg = get_settings()
    try:
        smb_cfg = smb_storage.resolve_smb_config_from_request(payload, cfg)
        created_subpath = await asyncio.to_thread(
            smb_storage.create_subdir, smb_cfg, payload.parent_path, payload.folder_name
        )
        return {
            "created_path": created_subpath,
            "display_path": smb_storage.format_smb_share_path(smb_cfg, created_subpath),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/storage/browse")
def browse_storage(
    path: str = Query(..., min_length=1),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    try:
        return storage.browse_storage_dir(path, cfg)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/storage/mkdir", status_code=201)
def create_storage_folder(
    payload: StorageMkdirRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, str]:
    cfg = get_settings()
    try:
        created = storage.create_storage_subdir(
            payload.parent_path, payload.folder_name, cfg
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"created_path": str(created)}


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


@router.post("/ai-vision/test")
async def test_ai_vision_connection(
    payload: AiVisionTestRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    cfg = get_settings()
    api_key = (
        payload.api_key
        if payload.api_key is not None and payload.api_key != ""
        else get_setting("ai_vision_api_key", cfg)
    )
    try:
        return await vision_ai.test_vision_ai_connection(
            provider=payload.provider,
            base_url=payload.base_url,
            model=payload.model,
            api_key=api_key,
        )
    except (ValueError, RuntimeError) as exc:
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
