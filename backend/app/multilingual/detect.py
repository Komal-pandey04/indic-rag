"""Per-message language + script detection for English, Hindi (Devanagari) and Hinglish (romanized Hindi)."""
import re
from dataclasses import dataclass, field

from app.multilingual.lexicon import ABBREVIATIONS_HINGLISH, HINGLISH_STRONG, HINGLISH_FUNCTION

DEV_RE = re.compile(r"[ऀ-ॿ]")
LAT_RE = re.compile(r"[A-Za-z]")
TOKEN_RE = re.compile(r"[A-Za-z]+")

# Variants that are strong Hinglish signals even though they are not in the base lexicon
_HING_VARIANTS = {k for k in ABBREVIATIONS_HINGLISH if k not in {"h", "sub", "kaun", "bare", "kha", "kaha"}}
_HING_ALL = HINGLISH_STRONG | _HING_VARIANTS

LANG_NAMES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}


@dataclass
class Detection:
    language: str  # en | hi | hinglish
    script: str  # latin | devanagari | mixed
    confidence: float
    detail: dict = field(default_factory=dict)


def devanagari_ratio(text: str) -> float:
    dev = len(DEV_RE.findall(text))
    lat = len(LAT_RE.findall(text))
    tot = dev + lat
    return dev / tot if tot else 0.0


def detect_language(text: str, previous: str | None = None) -> Detection:
    dev = len(DEV_RE.findall(text))
    lat = len(LAT_RE.findall(text))
    total = dev + lat
    if total == 0:
        return Detection(previous or "en", "latin", 0.2, {"reason": "no letters"})

    ratio = dev / total
    if ratio >= 0.2:  # Hindi, including Hindi sentences with English technical words
        return Detection("hi", "devanagari" if ratio > 0.8 else "mixed", min(1.0, 0.6 + ratio / 2), {"dev_ratio": round(ratio, 2)})
    if dev > 0:  # a little Devanagari among Latin text: treat as code-mixed Hindi only if Latin part looks Hinglish
        pass

    tokens = [t.lower() for t in TOKEN_RE.findall(text)]
    n = len(tokens)
    strong = sum(1 for t in tokens if t in _HING_ALL)
    # 'h' used as "hai" counts only when a stronger Hinglish signal is already present
    weak_h = sum(1 for t in tokens if t in {"h", "hn"})
    function_hits = sum(1 for t in tokens if t in HINGLISH_FUNCTION)
    detail = {"tokens": n, "strong": strong, "weak_h": weak_h, "function": function_hits}

    if strong >= 2 or (strong >= 1 and strong / max(n, 1) >= 0.15) or (strong >= 1 and weak_h >= 1):
        conf = min(0.95, 0.55 + 0.1 * strong)
        return Detection("hinglish", "mixed" if dev else "latin", conf, detail)

    # Very short / no evidence: low confidence, caller may fall back to the previous language
    conf = 0.9 if n >= 3 else 0.5
    return Detection("en", "latin", conf, detail)


def resolve_language(text: str, previous: str | None) -> Detection:
    """Detect per message; for very short, low-confidence messages keep the conversation language."""
    d = detect_language(text, previous)
    if previous and d.confidence < 0.6 and d.language != previous:
        d.detail["kept_previous"] = True
        d.language = previous
    return d


def check_output_language(text: str, target: str) -> bool:
    """Sanity check that a generated answer is in the requested language/script."""
    clean = re.sub(r"\[S\d+\]", " ", text)
    r = devanagari_ratio(clean)
    letters = len(DEV_RE.findall(clean)) + len(LAT_RE.findall(clean))
    if letters < 8:
        return True
    if target == "hi":
        return r >= 0.45  # technical terms may stay in English
    if target == "en":
        return r <= 0.05
    if target == "hinglish":
        if r > 0.05:
            return False
        tokens = [t.lower() for t in TOKEN_RE.findall(clean)]
        hits = sum(1 for t in tokens if t in _HING_ALL or t in HINGLISH_FUNCTION)
        return hits >= 1
    return True
