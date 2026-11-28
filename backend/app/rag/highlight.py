"""Pick the exact sentences inside a cited chunk that support the answer and return their word rectangles."""
import re

import numpy as np

from app.embeddings.providers import get_embedder
from app.pdf_processing.text_utils import rects_for_words, sentence_spans, span_text
from app.retrieval.hybrid import soft_overlap, tokenize

DATE_RX = re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b|\b\d{1,2}\s*(?:st|nd|rd|th)?\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|(?:deadline|last date|due date|exam)|तिथि|मार्च|परीक्षा|अंतिम", re.I)
DEF_RX = re.compile(r"\b(?:is defined as|refers to|is known as|is called|means|we define)\b|कहलाता|कहते हैं|परिभाषा|का अर्थ", re.I)
FIND_RX = re.compile(r"\b(?:results?|findings?|conclusion|we (?:found|conclude|observed)|outperform|achiev|accuracy)\b|परिणाम|निष्कर्ष", re.I)


def color_for(text: str) -> str:
    if DATE_RX.search(text):
        return "red"
    if DEF_RX.search(text):
        return "blue"
    if FIND_RX.search(text):
        return "green"
    return "yellow"


def best_sentences(words: list[list], chunk_start: int, chunk_end: int, query: str, answer: str, max_sentences: int = 2):
    spans = sentence_spans(words, chunk_start, chunk_end)
    if not spans:
        return []
    texts = [span_text(words, a, b) for a, b in spans]
    qt = set(tokenize(query))
    at = set(tokenize(re.sub(r"\[S\d+\]", " ", answer)))
    emb = get_embedder()
    try:
        sv = emb.embed_documents(texts)
        qv = emb.embed_query(query)
        dense = (sv @ qv).astype(float)
    except Exception:
        dense = np.zeros(len(texts))
    scored = []
    for i, (sp, tx) in enumerate(zip(spans, texts)):
        st = set(tokenize(tx))
        if not st:
            continue
        lex = soft_overlap(qt, st) * 0.6 + (len(at & st) / max(len(st), 1)) * 0.4
        score = 0.5 * lex + 0.5 * max(float(dense[i]), 0.0)
        scored.append((score, lex, float(dense[i]), sp, tx))
    scored.sort(key=lambda x: -x[0])
    # Only highlight sentences that genuinely relate to the question/answer (never arbitrary text on the page)
    keep = [x for x in scored if x[1] > 0.05 or x[2] > (0.35 if emb.cross_lingual else 0.2)][:max_sentences]
    if keep and len(keep) > 1 and keep[1][0] < 0.5 * keep[0][0]:
        keep = keep[:1]
    return keep


def highlight_for_chunk(page, chunk, query: str, answer: str):
    words = page.words
    sel = best_sentences(words, chunk.word_start, chunk.word_end, query, answer)
    rects, passage_parts = [], []
    for _, _, _, (a, b), tx in sorted(sel, key=lambda x: x[3][0]):
        rects += rects_for_words(words, a, b, page.width, page.height)
        passage_parts.append(tx)
    passage = " ".join(passage_parts)
    return rects, (passage or chunk.text[:400]), color_for(passage or "")
