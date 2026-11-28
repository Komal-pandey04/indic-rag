"""Server-side speech-to-text (optional). Browsers can use the Web Speech API directly; this endpoint backs
browsers without it (e.g. Firefox) and gives better Hindi / code-mixed recognition via Gemini or Whisper."""
import base64
import logging
import os
import tempfile

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)


class STTUnavailable(Exception):
    pass


def provider_name() -> str:
    s = get_settings()
    p = s.stt_provider
    if p == "auto":
        if s.gemini_api_key:
            return "gemini"
        try:
            import faster_whisper  # noqa: F401
            return "whisper"
        except Exception:
            return "none"
    return p


def transcribe(data: bytes, mime: str, hint: str | None = None) -> str:
    p = provider_name()
    s = get_settings()
    if p == "gemini":
        prompt = ("Transcribe this audio exactly as spoken. The speaker may use English, Hindi, or Hinglish (Hindi mixed with English). "
                  "Write Hindi speech in Devanagari unless the speaker clearly mixes English words in a Roman-script Hinglish sentence, "
                  "in which case keep the sentence in Roman script. Return only the transcript, nothing else.")
        from app.rag.llm import gemini_generate

        body = {"contents": [{"role": "user", "parts": [{"text": prompt}, {"inline_data": {"mime_type": mime or "audio/webm", "data": base64.b64encode(data).decode()}}]}]}
        with httpx.Client(timeout=60) as client:
            out = gemini_generate(s.gemini_api_key, s.gemini_model, body, client)
        return "".join(x.get("text", "") for x in out["candidates"][0]["content"]["parts"] if not x.get("thought")).strip()
    if p == "whisper":
        from faster_whisper import WhisperModel

        model = WhisperModel(s.whisper_model, compute_type="int8")
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
            f.write(data); path = f.name
        try:
            lang = {"hi-IN": "hi", "en-IN": "en", "en-US": "en"}.get(hint or "", None)
            segs, _ = model.transcribe(path, language=lang, vad_filter=True)
            return " ".join(x.text.strip() for x in segs).strip()
        finally:
            os.remove(path)
    raise STTUnavailable("Server-side speech recognition is not configured (set GEMINI_API_KEY or install faster-whisper).")
