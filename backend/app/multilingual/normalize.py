"""Query understanding: spelling/informal-text normalization that keeps the user's original question intact.

The normalized query is used ONLY for retrieval. The original question and detected language drive the answer.
Corrections use (1) a curated abbreviation/phonetic table, (2) the vocabulary of the selected documents (context),
(3) SymSpell edit-distance on an English frequency list. Hinglish words, numbers, dates, acronyms and
mid-sentence capitalized names are never touched.
"""
import difflib
import importlib.resources as ires
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache

from app.multilingual.detect import Detection, detect_language
from app.multilingual.lexicon import (ABBREVIATIONS_COMMON, ABBREVIATIONS_HINGLISH, EN_STOP, HINDI_STOP,
                                      HINGLISH_FUNCTION, HINGLISH_PROTECTED, HINGLISH_STRONG, DEVANAGARI_DIGITS)

TOKEN_SPLIT = re.compile(r"([A-Za-z][A-Za-z'’]*|[ऀ-ॿ]+|\d+(?:[.,/\-]\d+)*|\s+|.)", re.UNICODE)
LATIN_WORD = re.compile(r"^[A-Za-z][A-Za-z'’]*$")
DEV_WORD = re.compile(r"^[ऀ-ॿ]+$")

CLARIFY = {
    "en": "Could you tell me specifically what you would like to know from the document?",
    "hi": "कृपया स्पष्ट रूप से बताइए कि आप दस्तावेज़ से क्या जानना चाहते हैं?",
    "hinglish": "Aap document se exactly kya jaanna chahte hain? Thoda clearly bata dijiye.",
}


@lru_cache(maxsize=1)
def _symspell():
    from symspellpy import SymSpell

    sym = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
    path = ires.files("symspellpy").joinpath("frequency_dictionary_en_82_765.txt")
    sym.load_dictionary(str(path), term_index=0, count_index=1)
    # Hinglish words must count as "known" so they are never rewritten into English look-alikes
    for w in HINGLISH_STRONG | set(ABBREVIATIONS_HINGLISH.values()):
        sym.create_dictionary_entry(w, 10**9)
    return sym


_HINGLISH_TARGETS = frozenset(HINGLISH_STRONG | HINGLISH_PROTECTED | set(ABBREVIATIONS_HINGLISH.values()))


@lru_cache(maxsize=1)
def _english_words() -> frozenset:
    return frozenset(_symspell().words.keys())


@dataclass
class NormalizedQuery:
    original: str
    language: str
    script: str
    normalized: str
    corrections: list = field(default_factory=list)  # [{"from":..,"to":..,"reason":..}]
    needs_clarification: bool = False
    clarification: str = ""
    content_terms: list = field(default_factory=list)
    detection: Detection | None = None


def _clean(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    t = t.replace("​", "").replace("‌", "").replace("‍", "")
    t = t.replace("॥", "|").replace("।", ".")
    t = re.sub(r"([?!.,])\1+", r"\1", t)
    t = re.sub(r"\s+([?!.,;:])", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _fuzzy_doc(token: str, doc_vocab: set, cutoff: float) -> str | None:
    if not doc_vocab:
        return None
    m = difflib.get_close_matches(token, doc_vocab, n=1, cutoff=cutoff)
    return m[0] if m else None


def normalize_query(text: str, detection: Detection | None = None, doc_vocab: set | None = None) -> NormalizedQuery:
    det = detection or detect_language(text)
    lang = det.language
    cleaned = _clean(text)
    doc_vocab = {w.lower() for w in (doc_vocab or set())}
    english = _english_words()
    sym = _symspell()
    from symspellpy import Verbosity

    parts = TOKEN_SPLIT.findall(cleaned)
    out, corrections = [], []
    first_word_seen = False
    for part in parts:
        if LATIN_WORD.match(part):
            low = part.lower()
            is_first = not first_word_seen
            first_word_seen = True
            new = None
            reason = ""
            if part.isupper() and len(part) >= 2:  # acronym, keep
                out.append(part); continue
            if not is_first and part[0].isupper() and not part.isupper():  # proper noun mid-sentence
                out.append(part); continue
            if lang == "hinglish" and low in ABBREVIATIONS_HINGLISH and ABBREVIATIONS_HINGLISH[low] != low:
                new, reason = ABBREVIATIONS_HINGLISH[low], "hinglish-informal"
            elif low in ABBREVIATIONS_COMMON and low not in doc_vocab:
                new, reason = ABBREVIATIONS_COMMON[low], "abbreviation"
            elif low in HINGLISH_STRONG or low in HINGLISH_FUNCTION or low in HINGLISH_PROTECTED or low in ABBREVIATIONS_HINGLISH.values():
                pass  # correct Hinglish: leave as is
            elif low in doc_vocab or low in english or "'" in low or "’" in low:
                pass
            else:
                cand = None
                if len(low) >= 4:
                    cand = _fuzzy_doc(low, doc_vocab, 0.84)
                    if cand: reason = "document-context"
                if cand is None:
                    sugg = sym.lookup(low, Verbosity.CLOSEST, max_edit_distance=2 if len(low) >= 5 else 1, include_unknown=False)
                    if lang == "hinglish":
                        # Romanized Hindi has no standard spelling, so only accept confident fixes to English words
                        sugg = [x for x in sugg if len(x.term) >= 6 and len(low) >= 5 and x.term not in _HINGLISH_TARGETS
                                and (x.distance == 1 or (x.distance == 2 and len(x.term) >= 9))]
                    if sugg and sugg[0].distance >= 1:
                        # prefer a suggestion that also occurs in the document
                        ranked = sorted(sugg, key=lambda s: (s.distance, 0 if s.term in doc_vocab else 1, -s.count))
                        cand, reason = ranked[0].term, "spelling"
                if cand and cand != low:
                    new = cand
            if new:
                if part[0].isupper():
                    new = new[0].upper() + new[1:]
                corrections.append({"from": part, "to": new, "reason": reason})
                out.append(new)
            else:
                out.append(part)
        elif DEV_WORD.match(part):
            first_word_seen = True
            if doc_vocab and len(part) >= 5 and part not in HINDI_STOP and part.lower() not in doc_vocab:
                cand = _fuzzy_doc(part, doc_vocab, 0.9)
                if cand and cand != part:
                    corrections.append({"from": part, "to": cand, "reason": "document-context"})
                    out.append(cand); continue
            out.append(part)
        else:
            out.append(part)

    normalized = "".join(out).strip()
    norm_for_terms = normalized.translate(DEVANAGARI_DIGITS)
    terms = []
    for w in re.findall(r"[\wऀ-ॿ]+", norm_for_terms.lower()):
        if w in EN_STOP or w in HINDI_STOP or w in HINGLISH_FUNCTION or len(w) < 2 and not w.isdigit():
            continue
        terms.append(w)
    needs = len(terms) == 0
    return NormalizedQuery(
        original=text, language=lang, script=det.script, normalized=normalized, corrections=corrections,
        needs_clarification=needs, clarification=CLARIFY[lang] if needs else "", content_terms=terms, detection=det,
    )
