"""PyMuPDF text extraction with word coordinates, scanned-page detection and OCR fallback."""
import logging
import re
import time
from dataclasses import dataclass, field

import pymupdf

from app.core.config import get_settings

log = logging.getLogger(__name__)


class PDFError(Exception):
    pass


@dataclass
class PageData:
    number: int
    width: float
    height: float
    words: list = field(default_factory=list)
    text: str = ""
    method: str = "text"  # text | ocr | empty | failed
    error: str | None = None


def looks_garbled(text: str) -> bool:
    """Legacy-font PDFs often yield (cid:N), U+FFFD or private-use characters instead of real text."""
    if not text:
        return False
    bad = len(re.findall(r"\(cid:\d+\)|[�-]", text))
    return bad / max(len(text), 1) > 0.05 or "(cid:" in text


def open_pdf(data: bytes) -> pymupdf.Document:
    if not data.startswith(b"%PDF-"):
        raise PDFError("File is not a valid PDF (missing %PDF header).")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise PDFError(f"The PDF could not be opened: {e}")
    if doc.needs_pass:
        raise PDFError("The PDF is password protected. Remove the password and upload again.")
    if doc.page_count == 0:
        raise PDFError("The PDF has no pages.")
    return doc


def pdf_metadata(doc: pymupdf.Document) -> dict:
    m = doc.metadata or {}
    return {k: v for k, v in {"title": m.get("title"), "author": m.get("author"), "subject": m.get("subject"),
                              "creator": m.get("creator"), "producer": m.get("producer"),
                              "created": m.get("creationDate"), "page_count": doc.page_count}.items() if v}


def extract_page(doc: pymupdf.Document, index: int) -> PageData:
    s = get_settings()
    page = doc[index]
    rect = page.rect
    pd = PageData(number=index + 1, width=float(rect.width), height=float(rect.height))
    try:
        raw = page.get_text("words")  # (x0,y0,x1,y1,word,block,line,wordno)
        raw.sort(key=lambda w: (w[5], w[6], w[7]))
        words = [[round(w[0], 2), round(w[1], 2), round(w[2], 2), round(w[3], 2), w[4]] for w in raw if w[4].strip()]
        text = " ".join(w[4] for w in words)
        n_chars = len(text.strip())
        has_images = bool(page.get_images(full=True))
        needs_ocr = n_chars < 25 and (has_images or n_chars == 0) or looks_garbled(text)
        if needs_ocr:
            if not s.ocr_enabled:
                pd.method = "empty" if n_chars == 0 else "text"
                pd.error = "Page appears scanned or unreadable and OCR is disabled" if n_chars < 25 else None
            else:
                try:
                    from app.ocr.tesseract import ocr_page

                    ocr_words = ocr_page(page)
                    if ocr_words:
                        words, text = ocr_words, " ".join(w[4] for w in ocr_words)
                        pd.method = "ocr"
                    else:
                        pd.method = "empty"
                        pd.error = "No text could be recognised on this page (blank or low quality scan)"
                except Exception as e:
                    pd.method = "failed"
                    pd.error = f"OCR failed: {e}"
        if pd.method == "text" and not words:
            pd.method = "empty"
        pd.words, pd.text = words, text
    except Exception as e:  # never silently skip a page
        pd.method, pd.error = "failed", f"Text extraction failed: {e}"
    return pd


def extract_all(data: bytes, on_progress=None, deadline_s: int | None = None):
    """Yield PageData for every page. Raises PDFError on unrecoverable problems / limits."""
    s = get_settings()
    doc = open_pdf(data)
    if doc.page_count > s.max_pages:
        raise PDFError(f"The PDF has {doc.page_count} pages; the limit is {s.max_pages}.")
    t0 = time.monotonic()
    meta = pdf_metadata(doc)
    pages = []
    for i in range(doc.page_count):
        if deadline_s and time.monotonic() - t0 > deadline_s:
            raise PDFError(f"Processing timed out after page {i} of {doc.page_count}.")
        pages.append(extract_page(doc, i))
        if on_progress:
            on_progress((i + 1) / doc.page_count)
    doc.close()
    return meta, pages
