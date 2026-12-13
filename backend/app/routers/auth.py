from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import Settings, get_settings
from app.database import get_db, utc_now_iso
from app.models import LoginRequest, PasswordChangeRequest, UserResponse
from app.security import (
    SESSION_COOKIE_NAME,
    AuthenticatedUser,
    create_session_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _is_https_request(request: Request, cfg: Settings) -> bool:
    if cfg.public_base_url.strip().lower().startswith("https://"):
        return True
    if request.url.scheme == "https":
        return True
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    first_proto = forwarded_proto.split(",")[0].strip().lower()
    return first_proto == "https"


@router.post("/login", response_model=UserResponse)
def login(payload: LoginRequest, request: Request, response: Response) -> UserResponse:
    cfg = get_settings()
    username = payload.username.strip().lower()
    with get_db(cfg) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE LOWER(username) = ?",
            (username,),
        ).fetchone()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token = create_session_token(row["id"], row["username"], row["role"], cfg)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request, cfg),
        max_age=cfg.session_ttl_hours * 3600,
        path="/",
    )
    return UserResponse(id=row["id"], username=row["username"], role=row["role"])


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    cfg = get_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=_is_https_request(request, cfg),
        samesite="lax",
    )
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
def me(user: AuthenticatedUser = Depends(get_current_user)) -> UserResponse:
    return UserResponse(id=user.user_id, username=user.username, role=user.role)


@router.post("/password")
def change_password(
    payload: PasswordChangeRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, str]:
    cfg = get_settings()
    target_username = payload.target_username.strip().lower()
    new_hash = hash_password(payload.new_password)
    now = utc_now_iso()
    with get_db(cfg) as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE LOWER(username) = ?",
            (new_hash, now, target_username),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="User not found")
    return {"status": "updated", "username": target_username}
