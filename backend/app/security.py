from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Cookie, HTTPException, status

from app.config import Settings, get_settings

SESSION_COOKIE_NAME = "gcf_session"


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, salt_hex, digest_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return hmac.compare_digest(actual, expected)


class SecretBox:
    """Symmetric encryption and HMAC signing backed by APP_SECRET_KEY or secret.key."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        raw_secret = cfg.app_secret_key.strip()
        if not raw_secret:
            if cfg.secret_key_path.exists():
                raw_secret = cfg.secret_key_path.read_text(encoding="utf-8").strip()
            else:
                cfg.config_dir.mkdir(parents=True, exist_ok=True)
                raw_secret = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
                cfg.secret_key_path.write_text(raw_secret, encoding="utf-8")
                try:
                    os.chmod(cfg.secret_key_path, 0o600)
                except OSError:
                    pass

        key_material = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        self._hmac_key = key_material
        self._fernet = Fernet(base64.urlsafe_b64encode(key_material))

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken:
            return ""

    def sign_token(self, payload: dict) -> str:
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        sig = hmac.new(self._hmac_key, b64_payload.encode("ascii"), hashlib.sha256).digest()
        b64_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
        return f"{b64_payload}.{b64_sig}"

    def verify_token(self, token: str) -> dict | None:
        if not token or "." not in token:
            return None
        b64_payload, b64_sig = token.split(".", 1)
        expected_sig = hmac.new(
            self._hmac_key, b64_payload.encode("ascii"), hashlib.sha256
        ).digest()
        expected_b64_sig = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(b64_sig, expected_b64_sig):
            return None

        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        try:
            data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            return None

        if not isinstance(data, dict) or data.get("exp", 0) < int(time.time()):
            return None
        return data


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: int
    username: str
    role: str


def create_session_token(
    user_id: int, username: str, role: str, settings: Settings | None = None
) -> str:
    cfg = settings or get_settings()
    box = SecretBox(cfg)
    payload = {
        "uid": user_id,
        "username": username,
        "role": role,
        "exp": int(time.time()) + cfg.session_ttl_hours * 3600,
    }
    return box.sign_token(payload)


def parse_session_token(token: str | None, settings: Settings | None = None) -> AuthenticatedUser | None:
    if not token:
        return None
    box = SecretBox(settings or get_settings())
    data = box.verify_token(token)
    if not data:
        return None
    return AuthenticatedUser(
        user_id=int(data["uid"]),
        username=str(data["username"]),
        role=str(data["role"]),
    )


def get_current_user(
    gcf_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> AuthenticatedUser:
    user = parse_session_token(gcf_session)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user


def require_admin(
    gcf_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> AuthenticatedUser:
    user = get_current_user(gcf_session)
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return user
