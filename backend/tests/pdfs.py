"""Generate small test PDFs: English text, Hindi text, and a scanned (image-only) page."""
import io
import os

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

HINDI_FONT = next((p for p in ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"] if os.path.exists(p)), None)

EN_PAGES = [
    ["IndiGRAG Research Report", "The main objective of this research paper is to develop a multilingual retrieval system for Indian languages.",
     "Dr. Meera Nair of the Department of Computer Science at Delhi University led the project."],
    ["The final examination will be held on 12 March 2025 at the main campus.",
     "Students must submit the project report by 20 March 2025. Late submissions will be rejected.",
     "Retrieval accuracy reached 92.5% on the evaluation set. In conclusion, hybrid retrieval outperforms dense retrieval alone."],
]
HI_PAGES = [
    ["इस शोध पत्र का मुख्य उद्देश्य भारतीय भाषाओं के लिए एक बहुभाषी सूचना पुनर्प्राप्ति प्रणाली विकसित करना है।",
     "अंतिम परीक्षा 15 अप्रैल 2025 को आयोजित की जाएगी।"],
]


def _wrap_draw(c, lines, font, size=11):
    y = 780
    for line in lines:
        words, cur = line.split(" "), ""
        for w in words:
            if pdfmetrics.stringWidth(cur + " " + w, font, size) > 480:
                c.setFont(font, size); c.drawString(50, y, cur.strip()); y -= 16; cur = w
            else:
                cur += " " + w
        c.setFont(font, size); c.drawString(50, y, cur.strip()); y -= 22


def make_pdf(pages: list[list[str]], hindi: bool = False) -> bytes:
    buf = io.BytesIO()
    font = "Helvetica"
    if hindi:
        pdfmetrics.registerFont(TTFont("HiFont", HINDI_FONT))
        font = "HiFont"
    c = canvas.Canvas(buf, pagesize=A4)
    for lines in pages:
        _wrap_draw(c, lines, font)
        c.showPage()
    c.save()
    return buf.getvalue()


def english_pdf() -> bytes:
    return make_pdf(EN_PAGES)


def hindi_pdf() -> bytes:
    return make_pdf(HI_PAGES, hindi=True)


def scanned_pdf() -> bytes:
    """Render an English page to an image and embed only the image (no text layer)."""
    src = pymupdf.open(stream=make_pdf([["Scanned notice: the registration deadline is 5 January 2026.", "Bring your identity card to the office."]]), filetype="pdf")
    pix = src[0].get_pixmap(dpi=200)
    out = pymupdf.open()
    page = out.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    return out.tobytes()
