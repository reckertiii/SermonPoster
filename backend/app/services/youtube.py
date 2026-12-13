from __future__ import annotations

import ipaddress
import json
import mimetypes
import secrets
import ssl
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from app.config import Settings, get_settings
from app.database import get_setting, set_setting
from app.security import SecretBox

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
]

CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB resumable chunks
OAUTH_STATE_TTL_SECONDS = 30 * 60
MAX_CHUNK_RETRIES = 8


class YouTubeNotConfiguredError(RuntimeError):
    """Raised when YouTube OAuth client or authorization token is missing."""


def _client_config(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    client_id = get_setting("youtube_client_id", cfg).strip()
    client_secret = get_setting("youtube_client_secret", cfg).strip()
    if not client_id or not client_secret:
        raise YouTubeNotConfiguredError(
            "YouTube OAuth Client ID and Client Secret must be configured in Admin Settings."
        )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }


def _is_private_ip_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").strip()
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not ip.is_loopback and (ip.is_private or ip.is_link_local)


def _default_redirect_uri(request_base_url: str = "", settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    if cfg.public_base_url.strip():
        return f"{cfg.public_base_url.rstrip('/')}/api/youtube/callback"
    if request_base_url.strip():
        if _is_private_ip_url(request_base_url):
            return "http://localhost"
        return f"{request_base_url.rstrip('/')}/api/youtube/callback"
    return "http://localhost"


def extract_oauth_code_and_state(raw_input: str) -> tuple[str, str | None]:
    """Accept a raw OAuth code, URL-encoded code, query string, or full redirect URL."""
    clean = (raw_input or "").strip()
    if not clean:
        return "", None
    if "code=" in clean:
        query = urlparse(clean).query if "://" in clean else clean.lstrip("?")
        params = parse_qs(query, keep_blank_values=False)
        code_val = (params.get("code") or [""])[0].strip()
        state_val = (params.get("state") or [None])[0]
        return code_val, (state_val.strip() if isinstance(state_val, str) and state_val.strip() else None)
    return unquote(clean), None


def create_oauth_state(redirect_uri: str, settings: Settings | None = None) -> str:
    """Create a short-lived signed OAuth state token bound to the redirect URI."""
    cfg = settings or get_settings()
    return SecretBox(cfg).sign_token(
        {
            "purpose": "youtube_oauth",
            "redirect_uri": redirect_uri,
            "exp": int(time.time()) + OAUTH_STATE_TTL_SECONDS,
        }
    )


def verify_oauth_state(state: str | None, settings: Settings | None = None) -> dict[str, Any] | None:
    """Verify a signed YouTube OAuth state token and return its payload."""
    if not state:
        return None
    cfg = settings or get_settings()
    data = SecretBox(cfg).verify_token(state)
    if not data or data.get("purpose") != "youtube_oauth":
        return None
    return data


def get_auth_url(
    redirect_uri: str | None = None,
    request_base_url: str = "",
    settings: Settings | None = None,
) -> tuple[str, str]:
    """Generate Google OAuth authorization URL and persist the PKCE code_verifier."""
    cfg = settings or get_settings()
    resolved_redirect = (redirect_uri or "").strip() or _default_redirect_uri(
        request_base_url, cfg
    )
    code_verifier = secrets.token_urlsafe(64)
    flow = Flow.from_client_config(
        _client_config(cfg),
        scopes=YOUTUBE_SCOPES,
        redirect_uri=resolved_redirect,
        code_verifier=code_verifier,
        autogenerate_code_verifier=False,
    )
    state_token = create_oauth_state(resolved_redirect, cfg)
    set_setting(
        "youtube_pending_oauth_json",
        json.dumps(
            {
                "code_verifier": code_verifier,
                "redirect_uri": resolved_redirect,
                "created_at": int(time.time()),
            }
        ),
        is_encrypted=True,
        settings=cfg,
    )
    auth_url, _state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="select_account consent",
        state=state_token,
    )
    return auth_url, resolved_redirect


def exchange_code_for_token(
    code: str,
    redirect_uri: str | None = None,
    request_base_url: str = "",
    settings: Settings | None = None,
) -> None:
    """Exchange an authorization code (or pasted redirect URL) for OAuth tokens."""
    cfg = settings or get_settings()
    clean_code, embedded_state = extract_oauth_code_and_state(code)
    if not clean_code:
        raise ValueError("Missing authorization code.")

    pending: dict[str, Any] = {}
    raw_pending = get_setting("youtube_pending_oauth_json", cfg).strip()
    if raw_pending:
        try:
            loaded = json.loads(raw_pending)
            if isinstance(loaded, dict):
                pending = loaded
        except ValueError:
            pending = {}

    state_redirect = ""
    if embedded_state:
        verified = verify_oauth_state(embedded_state, cfg)
        if verified:
            state_redirect = str(verified.get("redirect_uri") or "").strip()

    resolved_redirect = (
        (redirect_uri or "").strip()
        or state_redirect
        or str(pending.get("redirect_uri") or "").strip()
        or _default_redirect_uri(request_base_url, cfg)
    )
    saved_verifier = str(pending.get("code_verifier") or "").strip() or None

    flow = Flow.from_client_config(
        _client_config(cfg),
        scopes=YOUTUBE_SCOPES,
        redirect_uri=resolved_redirect,
        code_verifier=saved_verifier,
        autogenerate_code_verifier=False,
    )
    fetch_kwargs: dict[str, Any] = {"code": clean_code}
    if saved_verifier:
        fetch_kwargs["code_verifier"] = saved_verifier
    flow.fetch_token(**fetch_kwargs)
    creds = flow.credentials
    set_setting("youtube_token_json", creds.to_json(), is_encrypted=True, settings=cfg)
    set_setting("youtube_pending_oauth_json", "", is_encrypted=True, settings=cfg)


def disconnect_youtube(settings: Settings | None = None) -> None:
    set_setting("youtube_token_json", "", is_encrypted=True, settings=settings)
    set_setting("youtube_pending_oauth_json", "", is_encrypted=True, settings=settings)


def get_credentials(settings: Settings | None = None) -> Credentials:
    """Load, refresh if needed, and return valid YouTube OAuth credentials."""
    cfg = settings or get_settings()
    raw_token = get_setting("youtube_token_json", cfg).strip()
    if not raw_token:
        raise YouTubeNotConfiguredError(
            "YouTube account is not connected yet. Connect it in Admin Settings."
        )

    info = json.loads(raw_token)
    creds = Credentials.from_authorized_user_info(info, scopes=YOUTUBE_SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        set_setting("youtube_token_json", creds.to_json(), is_encrypted=True, settings=cfg)
    if not creds.valid:
        raise YouTubeNotConfiguredError(
            "YouTube authorization expired or is invalid. Reconnect in Admin Settings."
        )
    return creds


def build_youtube_client(settings: Settings | None = None) -> Any:
    creds = get_credentials(settings)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def get_channel_status(settings: Settings | None = None) -> dict[str, Any]:
    """Return connection status and channel title if connected."""
    cfg = settings or get_settings()
    has_client = bool(
        get_setting("youtube_client_id", cfg).strip()
        and get_setting("youtube_client_secret", cfg).strip()
    )
    has_token = bool(get_setting("youtube_token_json", cfg).strip())
    if not has_client or not has_token:
        return {
            "configured": has_client,
            "connected": False,
            "channel_title": None,
            "channel_id": None,
            "error": None,
        }

    try:
        yt = build_youtube_client(cfg)
        resp = yt.channels().list(part="snippet", mine=True).execute()
        items = resp.get("items", [])
        if items:
            snippet = items[0].get("snippet", {})
            return {
                "configured": True,
                "connected": True,
                "channel_title": snippet.get("title"),
                "channel_id": items[0].get("id"),
                "error": None,
            }
        return {
            "configured": True,
            "connected": True,
            "channel_title": "Connected Channel",
            "channel_id": None,
            "error": None,
        }
    except Exception as exc:
        return {
            "configured": has_client,
            "connected": False,
            "channel_title": None,
            "channel_id": None,
            "error": str(exc),
        }


def list_playlists(settings: Settings | None = None) -> list[dict[str, Any]]:
    """Fetch all playlists owned by the authenticated YouTube channel."""
    yt = build_youtube_client(settings)
    playlists: list[dict[str, Any]] = []
    page_token: str | None = None

    while True:
        resp = (
            yt.playlists()
            .list(
                part="snippet,contentDetails",
                mine=True,
                maxResults=50,
                pageToken=page_token,
            )
            .execute()
        )
        for item in resp.get("items", []):
            snippet = item.get("snippet", {})
            details = item.get("contentDetails", {})
            playlists.append(
                {
                    "id": item["id"],
                    "title": snippet.get("title", "Untitled Playlist"),
                    "item_count": details.get("itemCount", 0),
                }
            )
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    return playlists


def create_playlist(
    title: str,
    privacy_status: str = "public",
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Create a new YouTube playlist and return its id and title."""
    yt = build_youtube_client(settings)
    resp = (
        yt.playlists()
        .insert(
            part="snippet,status",
            body={
                "snippet": {"title": title.strip()},
                "status": {"privacyStatus": privacy_status},
            },
        )
        .execute()
    )
    return {
        "id": resp["id"],
        "title": resp.get("snippet", {}).get("title", title.strip()),
        "item_count": 0,
    }


def _is_retryable_upload_error(exc: Exception) -> bool:
    if isinstance(exc, HttpError):
        status_code = int(getattr(exc.resp, "status", 0) or 0)
        return status_code in (500, 502, 503, 504)
    if isinstance(exc, (TimeoutError, OSError, ConnectionError, ssl.SSLError)):
        return True
    return type(exc).__name__ in {
        "HttpLib2Error",
        "ServerNotFoundError",
        "SSLHandshakeError",
        "SSLEOFError",
    }


def upload_video(
    video_path: Path,
    title: str,
    description: str,
    visibility: str = "private",
    playlist_id: str | None = None,
    thumbnail_path: Path | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
    settings: Settings | None = None,
    on_video_uploaded: Callable[[str, str], None] | None = None,
) -> dict[str, str]:
    """Resumably upload a video to YouTube, optionally set playlist and thumbnail."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    yt = build_youtube_client(settings)

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": "29",  # Nonprofits & Activism
        },
        "status": {
            "privacyStatus": visibility,
            "selfDeclaredMadeForKids": False,
        },
    }

    mime_type, _ = mimetypes.guess_type(str(video_path))
    media = MediaFileUpload(
        str(video_path),
        mimetype=mime_type or "video/*",
        chunksize=CHUNK_SIZE,
        resumable=True,
    )

    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    if progress_cb:
        progress_cb(1, "Starting resumable YouTube video upload...")

    response = None
    last_reported = 1
    retry_attempt = 0
    while response is None:
        try:
            status_obj, response = request.next_chunk()
            retry_attempt = 0
        except Exception as exc:
            if not _is_retryable_upload_error(exc) or retry_attempt >= MAX_CHUNK_RETRIES:
                raise
            retry_attempt += 1
            delay = min(2 ** retry_attempt, 30)
            if progress_cb:
                progress_cb(
                    last_reported,
                    f"Transient YouTube upload error ({exc}); retrying in {delay}s ({retry_attempt}/{MAX_CHUNK_RETRIES})...",
                )
            time.sleep(delay)
            continue

        if status_obj is not None and progress_cb:
            pct = max(1, min(95, int(status_obj.progress() * 95)))
            if pct != last_reported:
                last_reported = pct
                progress_cb(pct, f"Uploading video to YouTube ({pct}%)...")

    video_id = response["id"]
    youtube_url = f"https://www.youtube.com/watch?v={video_id}"
    studio_url = f"https://studio.youtube.com/video/{video_id}/edit"

    if on_video_uploaded:
        on_video_uploaded(video_id, youtube_url)

    if playlist_id:
        if progress_cb:
            progress_cb(96, "Adding video to YouTube playlist...")
        yt.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {
                        "kind": "youtube#video",
                        "videoId": video_id,
                    },
                }
            },
        ).execute()

    thumbnail_warning = ""
    if thumbnail_path and thumbnail_path.is_file():
        if progress_cb:
            progress_cb(98, "Uploading custom thumbnail to YouTube...")
        thumb_mime, _ = mimetypes.guess_type(str(thumbnail_path))
        thumb_media = MediaFileUpload(
            str(thumbnail_path),
            mimetype=thumb_mime or "image/jpeg",
            resumable=False,
        )
        try:
            yt.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
        except Exception as exc:
            thumbnail_warning = f"Thumbnail upload failed (video was still uploaded): {exc}"
            if progress_cb:
                progress_cb(99, thumbnail_warning)

    if progress_cb:
        progress_cb(100, f"YouTube upload complete: {youtube_url}")

    return {
        "video_id": video_id,
        "url": youtube_url,
        "studio_url": studio_url,
        "thumbnail_warning": thumbnail_warning,
    }
