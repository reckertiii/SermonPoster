from __future__ import annotations

import html

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from app.config import get_settings
from app.models import YouTubeExchangeCodeRequest, YouTubePlaylistCreate
from app.security import AuthenticatedUser, get_current_user, require_admin
from app.services import youtube as yt_service

router = APIRouter(prefix="/api/youtube", tags=["youtube"])


@router.get("/status")
def youtube_status(_user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    cfg = get_settings()
    return yt_service.get_channel_status(cfg)


@router.get("/auth-url")
def youtube_auth_url(
    request: Request,
    redirect_uri: str | None = Query(default=None),
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, str]:
    cfg = get_settings()
    try:
        auth_url, used_redirect = yt_service.get_auth_url(
            redirect_uri=redirect_uri,
            request_base_url=str(request.base_url),
            settings=cfg,
        )
    except yt_service.YouTubeNotConfiguredError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"auth_url": auth_url, "redirect_uri": used_redirect}


@router.get("/callback", response_class=HTMLResponse)
def youtube_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> HTMLResponse:
    if error:
        safe_err = html.escape(error)
        return HTMLResponse(
            f"<html><body style='font-family:sans-serif;padding:2rem;'>"
            f"<h2>YouTube Connection Failed</h2><p>{safe_err}</p>"
            f"<a href='/settings'>Return to Settings</a></body></html>",
            status_code=400,
        )
    if not code:
        raise HTTPException(status_code=400, detail="Missing authorization code")

    cfg = get_settings()
    verified_state = yt_service.verify_oauth_state(state, cfg)
    if not verified_state:
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:2rem;'>"
            "<h2>Invalid or Expired OAuth State</h2>"
            "<p>Please start the YouTube connection again from Admin Settings.</p>"
            "<a href='/settings'>Return to Settings</a></body></html>",
            status_code=400,
        )

    redirect_uri = str(verified_state.get("redirect_uri") or "").strip() or None
    try:
        yt_service.exchange_code_for_token(
            code=code,
            redirect_uri=redirect_uri,
            request_base_url=str(request.base_url),
            settings=cfg,
        )
    except Exception as exc:
        safe_err = html.escape(str(exc))
        return HTMLResponse(
            f"<html><body style='font-family:sans-serif;padding:2rem;'>"
            f"<h2>Could Not Complete YouTube Auth</h2><p>{safe_err}</p>"
            f"<p>If you used <code>http://localhost</code> as the redirect URI, copy the <code>code=</code> parameter and paste it in Admin Settings.</p>"
            f"<a href='/settings'>Return to Settings</a></body></html>",
            status_code=400,
        )

    return HTMLResponse(
        "<html><body style='font-family:sans-serif;padding:2rem;'>"
        "<h2>YouTube Connected!</h2>"
        "<p>Your channel is now authorized for GCF Sermon Poster.</p>"
        "<script>setTimeout(() => { window.location.href = '/settings'; }, 1200);</script>"
        "<a href='/settings'>Return to Settings</a></body></html>"
    )


@router.post("/exchange-code")
def youtube_exchange_code(
    payload: YouTubeExchangeCodeRequest,
    request: Request,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, bool]:
    cfg = get_settings()
    try:
        yt_service.exchange_code_for_token(
            code=payload.code,
            redirect_uri=payload.redirect_uri,
            request_base_url=str(request.base_url),
            settings=cfg,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Token exchange failed: {exc}") from exc
    return {"connected": True}


@router.post("/disconnect")
def youtube_disconnect(_admin: AuthenticatedUser = Depends(require_admin)) -> dict[str, bool]:
    yt_service.disconnect_youtube(get_settings())
    return {"connected": False}


@router.get("/playlists")
def youtube_playlists(_user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    cfg = get_settings()
    try:
        playlists = yt_service.list_playlists(cfg)
        return {"connected": True, "playlists": playlists, "error": None}
    except yt_service.YouTubeNotConfiguredError as exc:
        return {"connected": False, "playlists": [], "error": str(exc)}
    except Exception as exc:
        return {"connected": False, "playlists": [], "error": str(exc)}


@router.post("/playlists", status_code=201)
def youtube_create_playlist(
    payload: YouTubePlaylistCreate,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    cfg = get_settings()
    try:
        return yt_service.create_playlist(
            title=payload.title,
            privacy_status=payload.privacy_status,
            settings=cfg,
        )
    except yt_service.YouTubeNotConfiguredError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to create playlist: {exc}") from exc
