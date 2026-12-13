from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.config import Settings, get_settings
from app.database import get_setting

DESTRUCTIVE_TARGET_RE = re.compile(
    r"\b(delete|remove\s+sermon|sign\s*out|log\s*out|logout|cancel|exit|close\s+wizard|discard)\b",
    re.I,
)
ALLOWED_ACTIONS = {"click_text", "fill_input", "press_key", "wait", "none"}
ALLOWED_KEYS = {"Enter", "Tab", "Escape"}

SYSTEM_PROMPT = """You assist a church sermon automation browser bot navigating Nucleus (app.nucleus.church).
You are given a screenshot of the current browser page, a DOM screen summary, and the current navigation goal.
Respond with ONLY a single JSON object (no markdown commentary) with one next safe UI action:
- {"action": "click_text", "target": "<exact visible button/tab/option text>", "reason": "<short reason>"}
- {"action": "fill_input", "placeholder": "<visible placeholder or label>", "value": "<text>", "reason": "<short reason>"}
- {"action": "press_key", "key": "Enter" | "Tab" | "Escape", "reason": "<short reason>"}
- {"action": "wait", "reason": "<why waiting helps>"}
- {"action": "none", "reason": "<why no safe action applies>"}

Safety rules:
- NEVER suggest clicking Delete, Remove, Cancel, Exit, Sign Out, or Log Out.
- Only reference visible elements shown in the screenshot or DOM summary."""


@dataclass(frozen=True)
class AiVisionConfig:
    enabled: bool
    provider: Literal["ollama", "openai_compat"]
    base_url: str
    model: str
    api_key: str


def get_vision_ai_config(settings: Settings | None = None) -> AiVisionConfig:
    cfg = settings or get_settings()
    enabled = get_setting("ai_vision_enabled", cfg).strip().lower() == "true"
    raw_provider = get_setting("ai_vision_provider", cfg).strip().lower()
    provider: Literal["ollama", "openai_compat"] = (
        "openai_compat" if raw_provider == "openai_compat" else "ollama"
    )
    base_url = get_setting("ai_vision_base_url", cfg).strip()
    model = get_setting("ai_vision_model", cfg).strip() or "qwen2.5vl:7b"
    api_key = get_setting("ai_vision_api_key", cfg).strip()
    return AiVisionConfig(
        enabled=enabled,
        provider=provider,
        base_url=base_url,
        model=model,
        api_key=api_key,
    )


def is_vision_ai_enabled(settings: Settings | None = None) -> bool:
    ai_cfg = get_vision_ai_config(settings)
    return bool(ai_cfg.enabled and ai_cfg.base_url and ai_cfg.model)


def _validate_base_url(base_url: str) -> str:
    clean = (base_url or "").strip().rstrip("/")
    if not clean or not (clean.startswith("http://") or clean.startswith("https://")):
        raise ValueError("AI Server URL must start with http:// or https://")
    return clean


def _build_openai_url(base_url: str, endpoint: Literal["chat/completions", "models"]) -> str:
    clean = _validate_base_url(base_url)
    if clean.endswith("/chat/completions"):
        if endpoint == "chat/completions":
            return clean
        return clean[: -len("/chat/completions")] + "/models"
    if clean.endswith("/v1") or "/v1/" in clean:
        prefix = clean.split("/v1", 1)[0] + "/v1"
        return f"{prefix}/{endpoint}"
    return f"{clean}/v1/{endpoint}"


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S | re.I)
    if fenced:
        text = fenced.group(1).strip()
    elif not text.startswith("{"):
        brace = re.search(r"\{.*\}", text, re.S)
        if not brace:
            return None
        text = brace.group(0)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def parse_ai_navigation_action(raw_text: str) -> dict[str, Any]:
    """Validate and normalize a structured navigation suggestion from a vision model."""
    parsed = _extract_json_object(raw_text)
    if not parsed:
        return {"action": "none", "reason": "Could not parse AI response as JSON"}

    action = str(parsed.get("action") or "none").strip().lower()
    reason = str(parsed.get("reason") or "").strip()[:240]
    if action not in ALLOWED_ACTIONS:
        return {"action": "none", "reason": f"Unsupported AI action '{action}'"}

    if action == "click_text":
        target = str(parsed.get("target") or "").strip()
        if not target:
            return {"action": "none", "reason": "AI returned empty click target"}
        if DESTRUCTIVE_TARGET_RE.search(target):
            return {"action": "none", "reason": "Blocked destructive AI action"}
        return {"action": "click_text", "target": target[:120], "reason": reason}

    if action == "fill_input":
        placeholder = str(parsed.get("placeholder") or "").strip()
        raw_val = parsed.get("value")
        if not placeholder or not isinstance(raw_val, str):
            return {"action": "none", "reason": "AI returned incomplete fill_input action"}
        return {
            "action": "fill_input",
            "placeholder": placeholder[:120],
            "value": raw_val[:400],
            "reason": reason,
        }

    if action == "press_key":
        key = str(parsed.get("key") or "").strip()
        key_map = {k.lower(): k for k in ALLOWED_KEYS}
        canonical = key_map.get(key.lower())
        if not canonical:
            return {"action": "none", "reason": f"Unsupported AI key '{key}'"}
        return {"action": "press_key", "key": canonical, "reason": reason}

    if action == "wait":
        return {"action": "wait", "reason": reason}

    return {"action": "none", "reason": reason}


def _match_model_installed(desired_model: str, available_models: list[str]) -> bool:
    target = desired_model.strip().lower()
    if not target:
        return False
    for name in available_models:
        cand = name.strip().lower()
        if cand == target or (":" not in target and cand == f"{target}:latest"):
            return True
    return False


async def suggest_recovery_action(
    screenshot_bytes: bytes,
    screen_summary: str,
    goal: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Ask the configured local Vision AI server for one safe next recovery action."""
    ai_cfg = get_vision_ai_config(settings)
    if not ai_cfg.enabled or not ai_cfg.base_url or not ai_cfg.model:
        return {"action": "none", "reason": "Local Vision AI not enabled"}

    b64_img = base64.b64encode(screenshot_bytes).decode("ascii")
    user_prompt = (
        f"Goal: {goal}\n"
        f"Screen summary:\n{screen_summary}\n\n"
        "Return the single safest JSON action to progress toward the goal."
    )

    headers: dict[str, str] = {"Content-Type": "application/json"}
    if ai_cfg.api_key:
        headers["Authorization"] = f"Bearer {ai_cfg.api_key}"

    try:
        clean_base = _validate_base_url(ai_cfg.base_url)
        async with httpx.AsyncClient(timeout=45.0) as client:
            if ai_cfg.provider == "ollama":
                url = f"{clean_base}/api/chat"
                payload: dict[str, Any] = {
                    "model": ai_cfg.model,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1},
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt, "images": [b64_img]},
                    ],
                }
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                raw_content = str((data.get("message") or {}).get("content") or "")
            else:
                url = _build_openai_url(clean_base, "chat/completions")
                payload = {
                    "model": ai_cfg.model,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": f"data:image/png;base64,{b64_img}"},
                                },
                            ],
                        },
                    ],
                }
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                choices = data.get("choices") or []
                msg = choices[0].get("message") if choices else {}
                content_val = (msg or {}).get("content", "")
                if isinstance(content_val, list):
                    raw_content = "\n".join(
                        str(part.get("text") or "")
                        for part in content_val
                        if isinstance(part, dict)
                    )
                else:
                    raw_content = str(content_val or "")
        return parse_ai_navigation_action(raw_content)
    except Exception as exc:
        return {"action": "none", "reason": f"Local Vision AI error: {exc}"}


async def test_vision_ai_connection(
    provider: str,
    base_url: str,
    model: str,
    api_key: str = "",
) -> dict[str, Any]:
    """Verify connectivity to a self-hosted Ollama or OpenAI-compatible AI endpoint."""
    clean_url = _validate_base_url(base_url)
    clean_model = (model or "").strip()
    if not clean_model:
        raise ValueError("Vision Model name is required.")

    headers: dict[str, str] = {}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            if provider == "ollama":
                resp = await client.get(f"{clean_url}/api/tags", headers=headers)
                resp.raise_for_status()
                body = resp.json()
                models_raw = body.get("models") or []
                available = [
                    str(item.get("name") or "").strip()
                    for item in models_raw
                    if isinstance(item, dict) and str(item.get("name") or "").strip()
                ][:20]
            else:
                models_url = _build_openai_url(clean_url, "models")
                resp = await client.get(models_url, headers=headers)
                resp.raise_for_status()
                body = resp.json()
                models_raw = body.get("data") or []
                available = [
                    str(item.get("id") or "").strip()
                    for item in models_raw
                    if isinstance(item, dict) and str(item.get("id") or "").strip()
                ][:20]
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Could not connect to AI server at {clean_url}: {exc}") from exc
    except Exception as exc:
        raise RuntimeError(f"Unexpected error testing AI server at {clean_url}: {exc}") from exc

    installed = _match_model_installed(clean_model, available)
    if installed:
        msg = f"Connected to AI server. Model '{clean_model}' is installed and ready."
    elif provider == "ollama":
        msg = (
            f"Connected to Ollama, but '{clean_model}' is not pulled yet. "
            f"Run: ollama pull {clean_model}"
        )
    else:
        msg = (
            f"Connected to OpenAI-compatible server, but '{clean_model}' was not listed in /models."
        )

    return {
        "ok": True,
        "provider": provider,
        "model": clean_model,
        "model_installed": installed,
        "available_models": available,
        "message": msg,
    }
