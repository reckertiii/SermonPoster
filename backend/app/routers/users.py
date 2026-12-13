from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.database import get_db, utc_now_iso
from app.models import UserCreateRequest, UserDetailResponse, UserUpdateRequest
from app.security import AuthenticatedUser, hash_password, require_admin

router = APIRouter(prefix="/api/users", tags=["users"])


def _row_to_user_detail(row: sqlite3.Row) -> UserDetailResponse:
    return UserDetailResponse(
        id=row["id"],
        username=row["username"],
        role=row["role"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("", response_model=list[UserDetailResponse])
def list_users(
    _admin: AuthenticatedUser = Depends(require_admin),
) -> list[UserDetailResponse]:
    cfg = get_settings()
    with get_db(cfg) as conn:
        rows = conn.execute(
            "SELECT id, username, role, created_at, updated_at FROM users "
            "ORDER BY role ASC, username COLLATE NOCASE ASC"
        ).fetchall()
    return [_row_to_user_detail(r) for r in rows]


@router.post("", response_model=UserDetailResponse, status_code=201)
def create_user(
    payload: UserCreateRequest,
    _admin: AuthenticatedUser = Depends(require_admin),
) -> UserDetailResponse:
    cfg = get_settings()
    username = payload.username.strip().lower()
    if not username:
        raise HTTPException(status_code=400, detail="Username cannot be empty")
    now = utc_now_iso()
    pw_hash = hash_password(payload.password)
    try:
        with get_db(cfg) as conn:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, role, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (username, pw_hash, payload.role, now, now),
            )
            user_id = cur.lastrowid
            row = conn.execute(
                "SELECT id, username, role, created_at, updated_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Username already exists") from exc

    return _row_to_user_detail(row)


@router.put("/{user_id}", response_model=UserDetailResponse)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    admin: AuthenticatedUser = Depends(require_admin),
) -> UserDetailResponse:
    if payload.role is None and payload.password is None:
        raise HTTPException(
            status_code=400, detail="Provide a new role or password to update."
        )

    cfg = get_settings()
    now = utc_now_iso()
    with get_db(cfg) as conn:
        row = conn.execute(
            "SELECT id, username, role, created_at, updated_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="User not found")

        new_role = payload.role if payload.role is not None else row["role"]
        if new_role != row["role"]:
            if user_id == admin.user_id:
                raise HTTPException(status_code=400, detail="You cannot change your own role")
            if row["role"] == "admin" and new_role != "admin":
                admin_count = conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin'"
                ).fetchone()[0]
                if admin_count <= 1:
                    raise HTTPException(
                        status_code=400,
                        detail="Cannot demote the last remaining administrator",
                    )

        if payload.password is not None:
            new_hash = hash_password(payload.password)
            conn.execute(
                "UPDATE users SET role = ?, password_hash = ?, updated_at = ? WHERE id = ?",
                (new_role, new_hash, now, user_id),
            )
        else:
            conn.execute(
                "UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
                (new_role, now, user_id),
            )

        updated = conn.execute(
            "SELECT id, username, role, created_at, updated_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    return _row_to_user_detail(updated)


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    admin: AuthenticatedUser = Depends(require_admin),
) -> dict[str, bool]:
    if user_id == admin.user_id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    cfg = get_settings()
    with get_db(cfg) as conn:
        row = conn.execute(
            "SELECT id, role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="User not found")

        if row["role"] == "admin":
            admin_count = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'admin'"
            ).fetchone()[0]
            if admin_count <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot delete the last remaining administrator",
                )

        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return {"deleted": True}
