"""LLM provider layer: Gemini or Anthropic, chosen by configuration. Keys are read from the BACKEND environment only
and never returned by any endpoint. Every call has a timeout and failures raise LLMError with a readable reason, so
the app falls back to retrieval-only answers and shows why instead of hanging.

Environment:
    GEMINI_API_KEY (or GOOGLE_API_KEY) / ANTHROPIC_API_KEY
    INDICRAG_LLM_PROVIDER = auto | gemini | anthropic | none     (auto: Gemini key wins, then Anthropic)
    INDICRAG_LLM_MODEL    = model id for the chosen provider (check yours with GET /llm/check)
    INDICRAG_LLM_TIMEOUT  = seconds, default 30
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
# Aliases that Google documents as "latest"; verify yours with /llm/check because model names change over time.
DEFAULT_MODEL = {"gemini": "gemini-flash-latest", "anthropic": "claude-sonnet-5-5"}


class LLMError(RuntimeError):
    pass


def _env(name: str) -> str | None:
    return (os.environ.get(name) or "").strip() or None


def gemini_key() -> str | None:
    return _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY")


def provider() -> str:
    p = (_env("INDICRAG_LLM_PROVIDER") or "auto").lower()
    if p in ("gemini", "anthropic", "none"):
        return p
    if gemini_key():
        return "gemini"
    if _env("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "none"


def model_name() -> str:
    return _env("INDICRAG_LLM_MODEL") if _env("INDICRAG_LLM_MODEL") and not _stale_default() else DEFAULT_MODEL.get(provider(), "")


def _stale_default() -> bool:
    """An old INDICRAG_LLM_MODEL=claude-... left in .env must not be sent to Gemini."""
    return provider() == "gemini" and (_env("INDICRAG_LLM_MODEL") or "").lower().startswith("claude")


def configured() -> bool:
    p = provider()
    return (p == "gemini" and bool(gemini_key())) or (p == "anthropic" and bool(_env("ANTHROPIC_API_KEY")))


def _timeout() -> float:
    try:
        return float(_env("INDICRAG_LLM_TIMEOUT") or 30)
    except ValueError:
        return 30.0


def _gemini_request(method: str, path: str, body: dict | None = None) -> dict:
    key = gemini_key()
    if not key:
        raise LLMError("Gemini key missing: set GEMINI_API_KEY in the backend environment")
    req = urllib.request.Request(
        f"{GEMINI_BASE}/{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=_timeout()) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        hint = {400: "bad request or invalid model/key", 401: "key rejected", 403: "key not allowed for this API",
                404: "model name not found (run /llm/check to list valid models)",
                429: "quota or rate limit reached"}.get(e.code, "")
        raise LLMError(f"Gemini HTTP {e.code} ({hint}): {msg}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(f"could not reach Gemini within {_timeout():.0f}s: {getattr(e, 'reason', e)}") from None


def _gemini_generate(system: str, user: str) -> str:
    out = _gemini_request("POST", f"models/{model_name()}:generateContent", {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 2048},
    })
    cands = out.get("candidates") or []
    text = "".join(p.get("text", "") for p in ((cands[0].get("content") or {}).get("parts") or [])) if cands else ""
    if not text.strip():
        why = (out.get("promptFeedback") or {}).get("blockReason") or (cands[0].get("finishReason") if cands else "") or "empty reply"
        raise LLMError(f"Gemini returned no text ({why})")
    return text.strip()


def _anthropic_generate(system: str, user: str) -> str:
    import anthropic

    try:
        client = anthropic.Anthropic(api_key=_env("ANTHROPIC_API_KEY"), timeout=_timeout())
        msg = client.messages.create(model=model_name(), max_tokens=900, system=system,
                                     messages=[{"role": "user", "content": user}])
    except Exception as e:  # keep the reason readable; the SDK never includes the key
        raise LLMError(f"Anthropic call failed: {type(e).__name__}: {e}") from None
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()


def generate(system: str, user: str) -> str:
    p = provider()
    if p == "gemini":
        return _gemini_generate(system, user)
    if p == "anthropic":
        return _anthropic_generate(system, user)
    raise LLMError("no LLM provider configured")


def check() -> dict:
    """Diagnostic for GET /llm/check. Never includes the key."""
    info = {"provider": provider(), "model": model_name(), "key_present": configured(), "ok": False, "error": ""}
    if not configured():
        info["error"] = "no API key visible to the backend process (set it before starting uvicorn, or put it in .env)"
        return info
    try:
        if info["provider"] == "gemini":
            listing = _gemini_request("GET", "models?pageSize=200")
            usable = sorted(m["name"].removeprefix("models/") for m in listing.get("models", [])
                            if "generateContent" in m.get("supportedGenerationMethods", []))
            info["models_available_to_your_key"] = usable[:60]
            if info["model"] not in usable:
                info["error"] = (f"model '{info['model']}' is not available to your key; "
                                 "set INDICRAG_LLM_MODEL to one of models_available_to_your_key")
                return info
        reply = generate("Reply with the single word OK.", "ping")
        info["ok"], info["sample_reply"] = True, reply[:40]
    except LLMError as e:
        info["error"] = str(e)
    return info
