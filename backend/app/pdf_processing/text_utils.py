"""Sentence segmentation and highlight geometry over a page's word list ([x0,y0,x1,y1,text])."""
import re

ABBR = {"dr", "prof", "mr", "mrs", "ms", "fig", "eq", "eqs", "e.g", "i.e", "etc", "vs", "al", "no", "sec", "ref", "approx",
        "dept", "univ", "st", "jr", "sr", "inc", "ltd", "pvt", "co", "vol", "pp", "ch", "डॉ", "प्रो", "श्री"}
END = re.compile(r"[.?!।॥]+[\"')\]”’]*$")
MAX_SENT_WORDS = 70


def sentence_spans(words: list[list], start: int = 0, end: int | None = None) -> list[tuple[int, int]]:
    """Return [(w_start, w_end)) ...] word-index spans of sentences."""
    end = len(words) if end is None else end
    spans, s = [], start
    for i in range(start, end):
        tok = words[i][4]
        is_end = bool(END.search(tok))
        if is_end:
            base = tok.rstrip(".?!।॥\"')]”’").lower()
            if tok.endswith(".") and (base in ABBR or (len(base) == 1 and base.isalpha())):
                is_end = False
            # a lowercase continuation after a period usually means no sentence break
            elif tok.endswith(".") and i + 1 < end and words[i + 1][4][:1].islower():
                is_end = False
        if is_end or i - s + 1 >= MAX_SENT_WORDS:
            spans.append((s, i + 1)); s = i + 1
    if s < end:
        spans.append((s, end))
    return spans


def span_text(words, a, b) -> str:
    return " ".join(w[4] for w in words[a:b])


def rects_for_words(words: list[list], a: int, b: int, page_w: float, page_h: float) -> list[list[float]]:
    """Merge words a..b into per-line rectangles, returned as fractions [x, y, w, h] of the page."""
    if not page_w or not page_h or a >= b:
        return []
    lines: list[list[float]] = []
    for w in words[a:b]:
        x0, y0, x1, y1 = w[:4]
        placed = False
        for ln in lines:
            ly0, ly1 = ln[1], ln[3]
            overlap = min(y1, ly1) - max(y0, ly0)
            if overlap > 0.5 * min(y1 - y0, ly1 - ly0) and x0 <= ln[2] + 12:
                ln[0], ln[1], ln[2], ln[3] = min(ln[0], x0), min(ln[1], y0), max(ln[2], x1), max(ln[3], y1)
                placed = True
                break
        if not placed:
            lines.append([x0, y0, x1, y1])
    return [[round(l[0] / page_w, 5), round(l[1] / page_h, 5), round((l[2] - l[0]) / page_w, 5), round((l[3] - l[1]) / page_h, 5)] for l in lines]
