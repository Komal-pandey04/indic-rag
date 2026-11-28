"""Date extraction (English + Hindi). Never infers a missing year and never resolves ambiguous numeric dates."""
import re
from datetime import date

from app.multilingual.lexicon import DEVANAGARI_DIGITS

EN_MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
EN_MONTHS.update({"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12})
HI_MONTHS = {"जनवरी": 1, "फ़रवरी": 2, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8,
             "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "अक्तूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12}

_EN_M = "|".join(sorted(EN_MONTHS, key=len, reverse=True))
_HI_M = "|".join(sorted(HI_MONTHS, key=len, reverse=True))
D = r"(\d{1,2}|[०-९]{1,2})"
Y = r"(\d{4}|[०-९]{4})"

PATTERNS = [
    ("dmy_en", re.compile(rf"\b{D}(?:st|nd|rd|th)?[\s\-/.]*({_EN_M})\.?,?(?:[\s\-/.,]+{Y})?\b", re.I)),
    ("mdy_en", re.compile(rf"\b({_EN_M})\.?\s+{D}(?:st|nd|rd|th)?(?:,?\s+{Y})?\b", re.I)),
    ("dmy_hi", re.compile(rf"{D}\s*({_HI_M})(?:[\s,]+{Y})?")),
    ("iso", re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")),
    ("num", re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")),
]

CATEGORIES = [
    ("exam", r"exam|test|viva|assessment|परीक्षा|इम्तिहान"),
    ("submission", r"submi|deadline|due|last date|closing|जमा|अंतिम\s*तिथि|अंतिम\s*तारीख"),
    ("registration", r"regist|enrol|apply|application|admission|पंजीकरण|आवेदन|प्रवेश"),
    ("expiry", r"expir|valid\s*(?:till|until|upto|up to)|validity|वैध|समाप्त"),
    ("milestone", r"milestone|phase|deliverable|review|presentation|चरण"),
    ("event", r"event|schedule|seminar|conference|workshop|meeting|ceremony|lecture|कार्यक्रम|सम्मेलन|कार्यशाला"),
]


def _n(x: str) -> int:
    return int(x.translate(DEVANAGARI_DIGITS))


def category_for(sentence: str) -> str:
    low = sentence.lower()
    for name, pat in CATEGORIES:
        if re.search(pat, low):
            return name
    return "other"


def _valid(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def find_dates(sentence: str) -> list[dict]:
    found, spans = [], []
    for kind, rx in PATTERNS:
        for m in rx.finditer(sentence):
            if any(m.start() < e and s < m.end() for s, e in spans):
                continue
            g = m.groups()
            note, norm, partial = "", None, None
            if kind == "dmy_en":
                d, mo, y = _n(g[0]), EN_MONTHS[g[1].lower()], (_n(g[2]) if g[2] else None)
            elif kind == "mdy_en":
                mo, d, y = EN_MONTHS[g[0].lower()], _n(g[1]), (_n(g[2]) if g[2] else None)
            elif kind == "dmy_hi":
                d, mo, y = _n(g[0]), HI_MONTHS[g[1]], (_n(g[2]) if g[2] else None)
            elif kind == "iso":
                y, mo, d = int(g[0]), int(g[1]), int(g[2])
            else:  # numeric: dd/mm/yyyy vs mm/dd/yyyy
                a, b, yy = int(g[0]), int(g[1]), g[2]
                if len(yy) == 2:
                    d, mo, y, note = a, b, None, "two-digit year; century not assumed"
                    partial = f"{a:02d}/{b:02d}"
                    spans.append((m.start(), m.end()))
                    found.append({"as_written": m.group(0), "normalized": None, "partial": partial, "note": note, "start": m.start(), "end": m.end()})
                    continue
                y = int(yy)
                if a > 12 and b <= 12:
                    d, mo = a, b
                elif b > 12 and a <= 12:
                    mo, d = a, b
                elif a == b:
                    d, mo = a, b
                else:
                    spans.append((m.start(), m.end()))
                    found.append({"as_written": m.group(0), "normalized": None, "partial": None,
                                  "note": "ambiguous: could be DD/MM/YYYY or MM/DD/YYYY", "start": m.start(), "end": m.end()})
                    continue
            dt = _valid(y, mo, d) if y else None
            if y and not dt:
                continue  # impossible date, ignore
            if y is None:
                if not _valid(2000, mo, d) and not (mo == 2 and d == 29):
                    continue
                note, partial = "year not stated in the document", f"{mo:02d}-{d:02d}"
            spans.append((m.start(), m.end()))
            found.append({"as_written": m.group(0), "normalized": dt.isoformat() if dt else None, "partial": partial,
                          "note": note, "start": m.start(), "end": m.end()})
    return found
