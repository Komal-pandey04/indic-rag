import io
import logging
import os
import shutil
from functools import lru_cache

import pymupdf
import pytesseract
from PIL import Image

from app.core.config import get_settings

log = logging.getLogger(__name__)

_STANDARD_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe"),
    os.path.expandvars(r"%APPDATA%\Tesseract-OCR\tesseract.exe"),
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
]


def _ensure_tesseract_configured():
    s = get_settings()
    configured = s.tesseract_path
    if configured and os.path.exists(configured):
        pytesseract.pytesseract.tesseract_cmd = configured
        tessdata = os.path.join(os.path.dirname(configured), "tessdata")
        if os.path.isdir(tessdata) and not os.environ.get("TESSDATA_PREFIX"):
            os.environ["TESSDATA_PREFIX"] = tessdata
        return
    if shutil.which("tesseract"):
        return
    for p in _STANDARD_PATHS:
        if os.path.exists(p):
            pytesseract.pytesseract.tesseract_cmd = p
            tessdata = os.path.join(os.path.dirname(p), "tessdata")
            if os.path.isdir(tessdata) and not os.environ.get("TESSDATA_PREFIX"):
                os.environ["TESSDATA_PREFIX"] = tessdata
            log.info("Auto-configured Tesseract path: %s", p)
            return


_ensure_tesseract_configured()


@lru_cache(maxsize=1)
def available_langs() -> set[str]:
    _ensure_tesseract_configured()
    try:
        return set(pytesseract.get_languages(config=""))
    except Exception as e:
        log.warning("Could not list Tesseract languages: %s", e)
        return set()


@lru_cache(maxsize=1)
def resolve_langs() -> str:
    want = [l for l in get_settings().ocr_langs.split("+") if l]
    have = available_langs()
    use = [l for l in want if l in have] or (["eng"] if "eng" in have else [])
    if not use:
        raise RuntimeError("Tesseract is not installed or has no language data")
    if len(use) < len(want):
        log.info("Tesseract using OCR language: %s (language data not installed for %s)", "+".join(use), set(want) - set(use))
    return "+".join(use)


def ocr_page(page: pymupdf.Page) -> list[list]:
    """Run OCR on a rendered page and return words as [x0,y0,x1,y1,text] in PDF points."""
    s = get_settings()
    scale = s.ocr_dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    data = pytesseract.image_to_data(img, lang=resolve_langs(), output_type=pytesseract.Output.DICT, config="--psm 3")
    words = []
    for i, txt in enumerate(data["text"]):
        txt = (txt or "").strip()
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1
        if not txt or conf < 30:
            continue
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        words.append([x / scale, y / scale, (x + w) / scale, (y + h) / scale, txt])
    return words
