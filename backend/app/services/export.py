import io
import os
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

FONT_CANDIDATES = [os.getenv("PDF_FONT_PATH", ""), "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
                   "/usr/share/fonts/truetype/freefont/FreeSerif.ttf", "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"]
_font = None


def _get_font() -> str:
    global _font
    if _font:
        return _font
    for p in FONT_CANDIDATES:
        if p and os.path.exists(p):
            pdfmetrics.registerFont(TTFont("IndiFont", p))
            _font = "IndiFont"
            return _font
    _font = "Helvetica"  # Devanagari text will not render without a font; Docker image installs one
    return _font


def insights_pdf(filename: str, rows) -> bytes:
    font = _get_font()
    ss = getSampleStyleSheet()
    h = ParagraphStyle("h", parent=ss["Heading2"], fontName=font)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=font, fontSize=9, leading=12)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"Insights - {filename}")
    story = [Paragraph(escape(f"Document Insights: {filename}"), h), Spacer(1, 8)]
    last = None
    for r in rows:
        if r.kind != last:
            story += [Spacer(1, 6), Paragraph(escape(r.kind.replace("_", " ").title()), h)]
            last = r.kind
        norm = f" ({escape(r.normalized)})" if r.normalized else ""
        story.append(Paragraph(f"<b>{escape(r.label)}</b>{norm} - page {r.page_number}<br/>{escape((r.description or r.source_text)[:300])}", body))
        story.append(Spacer(1, 4))
    doc.build(story)
    return buf.getvalue()
