"""Rule-based document insight extraction. Every insight carries its page, source sentence and highlight rects.
These are heuristics (no LLM): they only report what the text states, and cap volume per kind."""
import re
from collections import Counter

from app.extraction.dates import category_for, find_dates
from app.multilingual.lexicon import DEVANAGARI_DIGITS, EN_STOP, HINDI_STOP
from app.pdf_processing.text_utils import rects_for_words, sentence_spans, span_text

MAX_PER_KIND = {"date": 80, "entity": 120, "number": 100, "definition": 40, "formula": 30, "objective": 15, "methodology": 15,
                "finding": 25, "conclusion": 15, "action": 40, "key_point": 12}

ORG_SUFFIX = r"University|Institute|Institution|College|School|Academy|Laboratory|Lab|Department|Ministry|Board|Council|Foundation|Hospital|Bank|Commission|Authority|Corporation|Corp\.?|Company|Limited|Ltd\.?|Pvt\.?|Inc\.?|Society|Association|Centre|Center"
ORG_EN = re.compile(rf"\b((?:[A-Z][\w&.\-]*\s+){{1,4}}(?:{ORG_SUFFIX})(?:\s+of\s+(?:[A-Z][\w&.\-]*\s*){{1,3}})?|(?:University|Institute|Department|Ministry|College|School)\s+of\s+(?:[A-Z][\w&.\-]*\s*){{1,3}})")
ORG_HI = re.compile(r"((?:[ऀ-ॿ]+\s+){0,3}(?:विश्वविद्यालय|संस्थान|महाविद्यालय|विद्यालय|विभाग|मंत्रालय|कंपनी|बोर्ड|आयोग|परिषद))")
PERSON_EN = re.compile(r"\b(?:Dr|Prof|Mr|Mrs|Ms|Shri|Smt|Sri)\.?\s+((?:[A-Z][a-z]+\.?\s?){1,3})")
PERSON_HI = re.compile(r"(?:डॉ\.?|प्रो\.?|श्री|श्रीमती|श्रीमान)\s+((?:[ऀ-ॿ]+\s?){1,3})")
LOCATIONS = """Delhi|New Delhi|Mumbai|Kolkata|Chennai|Bengaluru|Bangalore|Hyderabad|Pune|Ahmedabad|Jaipur|Lucknow|Kanpur|Nagpur|Bhopal|Indore|Patna|Chandigarh|Kochi|Guwahati|Noida|Gurugram|Gurgaon|Varanasi|Allahabad|Prayagraj|Roorkee|Dehradun|Ranchi|Bhubaneswar|India|Uttar Pradesh|Maharashtra|Karnataka|Tamil Nadu|Kerala|Gujarat|Rajasthan|Punjab|Haryana|Bihar|Odisha|West Bengal|Madhya Pradesh|Telangana|Andhra Pradesh|Assam|United States|USA|United Kingdom|UK|China|Japan|Germany|France|Singapore|Australia|Canada""".split("|")
LOC_RX = re.compile(r"\b(" + "|".join(sorted(map(re.escape, LOCATIONS), key=len, reverse=True)) + r")\b")
LOC_HI = {"दिल्ली": "Delhi", "मुंबई": "Mumbai", "भारत": "India", "कोलकाता": "Kolkata", "चेन्नई": "Chennai", "पुणे": "Pune", "जयपुर": "Jaipur", "लखनऊ": "Lucknow", "उत्तर प्रदेश": "Uttar Pradesh", "बेंगलुरु": "Bengaluru"}

NUM_RX = [
    ("percentage", re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?%")),
    ("amount", re.compile(r"(?:₹|Rs\.?|INR|\$|USD|€|£)\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:lakh|lakhs|crore|crores|million|billion|thousand|k)\b)?|\b\d[\d,]*(?:\.\d+)?\s?(?:rupees|dollars|lakh|crore|रुपये|रुपए)", re.I)),
    ("marks", re.compile(r"\b\d+(?:\.\d+)?\s*(?:marks?|अंक)\b|\b(?:marks?|अंक)\s*[:\-=]\s*\d+(?:\.\d+)?", re.I)),
    ("measurement", re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?(?:kg|mg|km|cm|mm|ml|GB|MB|KB|TB|Hz|kHz|MHz|GHz|°C|°F|ms|mins?|hours?|hrs?)\b")),
]
YEAR_RX = re.compile(r"\b(?:19|20)\d{2}\b")
STAT_WORDS = re.compile(r"accuracy|precision|recall|f1|f-score|mean|average|median|std|p-value|increase|decrease|improv|reduc|growth|rate|ratio|correlation|कुल|औसत|प्रतिशत|वृद्धि|सटीकता", re.I)

DEF_PATTERNS = [
    re.compile(r"^(?P<t>[A-Z][\w\s\-/()]{1,60}?)\s+(?:is|are)\s+(?:formally\s+)?(?:defined as|called|known as|referred to as)\s+(?P<d>.+)", re.S),
    re.compile(r"^(?P<t>[A-Z][\w\s\-/()]{1,60}?)\s+(?:refers to|means|denotes|can be defined as)\s+(?P<d>.+)", re.S),
    re.compile(r"\b[Ww]e define\s+(?P<t>[\w\s\-]{2,50}?)\s+as\s+(?P<d>.+)", re.S),
    re.compile(r"^(?P<d>.+?)\s+(?:is|are) (?:termed|known) as\s+(?P<t>[\w\s\-]{2,50})", re.S),
    re.compile(r"^(?P<t>[ऀ-ॿ][ऀ-ॿ\s\-]{1,50}?)\s+(?:वह|वे|उस|ऐसा|ऐसी)?.*?(?:कहलाता है|कहलाती है|कहते हैं|कहा जाता है|कहलाते हैं)", re.S),
    re.compile(r"(?P<t>^[ऀ-ॿ][ऀ-ॿ\s\-]{1,50}?)\s+(?:का अर्थ है|से तात्पर्य है|की परिभाषा)\s*(?P<d>.*)", re.S),
]
FORMULA_RX = re.compile(r"[=≈≤≥∑∫√±×÷]")
OBJECTIVE = re.compile(r"\b(?:objectives?|aims?|goals?|purpose)\s+(?:of|is|are)\b|\bthis\s+(?:paper|study|work|research|project|report)\s+(?:aims?|proposes?|presents?|investigates?|studies|explores?|develops?)|उद्देश्य|लक्ष्य", re.I)
METHOD = re.compile(r"\b(?:methodolog|we\s+(?:use|used|employ|employed|adopt|adopted|propose|proposed|train|trained|collect|collected)|the\s+proposed\s+(?:method|approach|system|model)|approach\s+(?:is|uses)|dataset)|पद्धति|विधि|कार्यप्रणाली", re.I)
FINDING = re.compile(r"\b(?:results?\s+(?:show|indicate|demonstrate|reveal|suggest)|we\s+(?:found|observed|achieve[d]?|obtain(?:ed)?)|outperform|achieves?|improved?\s+by|significantly)|परिणाम|पाया गया|प्राप्त हुआ", re.I)
CONCLUSION = re.compile(r"\b(?:in\s+conclusion|we\s+conclude|concluded?\s+that|to\s+conclude|conclusions?)\b|निष्कर्ष", re.I)
ACTION = re.compile(r"\b(?:must|shall|should|required|mandatory|need\s+to|needs\s+to|ensure|submit|bring|carry|attach|do\s+not|don't|warning|caution|note\s*:|important\s*:|failure\s+to|penalty|will\s+be\s+(?:rejected|disqualified))\b|अनिवार्य|कृपया|जमा करें|साथ लाएं|साथ लाना|चेतावनी|ध्यान दें|आवश्यक|सावधान|नहीं करें|न करें", re.I)
REQ_DOC = re.compile(r"documents?\s+required|required\s+documents?|bring|attach|certificate|id\s*proof|photograph|marksheet|आवश्यक\s+दस्तावेज़?|प्रमाण\s*पत्र|साथ\s+(?:लाएं|लाना)", re.I)
WARNING = re.compile(r"warning|caution|do\s+not|don't|failure\s+to|penalty|disqualif|reject|चेतावनी|सावधान|नहीं|दंड", re.I)


def _color(kind: str) -> str:
    return {"date": "red", "definition": "blue", "finding": "green", "conclusion": "green"}.get(kind, "yellow")


def _terms(text: str):
    for w in re.findall(r"[\wऀ-ॿ]+", text.lower().translate(DEVANAGARI_DIGITS)):
        if len(w) > 2 and w not in EN_STOP and w not in HINDI_STOP:
            yield w


def extract_insights(pages: list[dict]) -> list[dict]:
    """pages: [{number, width, height, words}] -> list of insight dicts."""
    out: list[dict] = []
    counts: Counter = Counter()
    seen: set = set()
    ent_seen: dict = {}
    sent_scores = []  # for key points

    def add(kind, label, page, a, b, words, text, **kw):
        key = (kind, label.lower()[:80], page["number"])
        if key in seen or counts[kind] >= MAX_PER_KIND.get(kind, 50):
            return
        seen.add(key); counts[kind] += 1
        out.append({"kind": kind, "label": label[:290], "page_number": page["number"], "source_text": text[:700],
                    "rects": rects_for_words(words, a, b, page["width"], page["height"]), "color": kw.pop("color", _color(kind)), **kw})

    doc_tf: Counter = Counter()
    page_sentences = []
    for page in pages:
        words = page["words"]
        for a, b in sentence_spans(words):
            text = span_text(words, a, b)
            if len(text) < 12:
                continue
            page_sentences.append((page, a, b, text))
            doc_tf.update(_terms(text))

    for page, a, b, text in page_sentences:
        words = page["words"]
        if len(text) > 700:
            pass
        # ---- dates
        dspans = []
        for d in find_dates(text):
            dspans.append((d["start"], d["end"]))
            cat = category_for(text)
            desc = text[:240]
            add("date", d["as_written"], page, a, b, words, text, normalized=d["normalized"], description=desc,
                extra={"category": cat, "partial": d.get("partial"), "note": d.get("note", "")}, color="red")
        # ---- entities
        for m in ORG_EN.finditer(text):
            name = re.sub(r"\s+", " ", m.group(1)).strip(" .,")
            low = name.lower()
            et = "university" if re.search(r"university|institute|college|school|academy", low) else "company" if re.search(r"ltd|limited|pvt|inc|corp|company", low) else "department" if re.search(r"department", low) else "organization"
            _entity(ent_seen, et, name, page, a, b, words, text, add)
        for m in ORG_HI.finditer(text):
            name = re.sub(r"\s+", " ", m.group(1)).strip()
            et = "university" if re.search("विश्वविद्यालय|संस्थान|महाविद्यालय|विद्यालय", name) else "department" if "विभाग" in name else "organization"
            _entity(ent_seen, et, name, page, a, b, words, text, add)
        for m in PERSON_EN.finditer(text):
            _entity(ent_seen, "person", m.group(0).strip(" .,"), page, a, b, words, text, add)
        for m in PERSON_HI.finditer(text):
            _entity(ent_seen, "person", m.group(0).strip(), page, a, b, words, text, add)
        for m in LOC_RX.finditer(text):
            _entity(ent_seen, "location", m.group(1), page, a, b, words, text, add)
        for hi, en in LOC_HI.items():
            if hi in text:
                _entity(ent_seen, "location", hi, page, a, b, words, text, add)
        # ---- numbers
        numtext = text.translate(DEVANAGARI_DIGITS)
        used = []
        for kind, rx in NUM_RX:
            for m in rx.finditer(numtext):
                if any(m.start() < e and s < m.end() for s, e in used):
                    continue
                used.append((m.start(), m.end()))
                add("number", m.group(0).strip(), page, a, b, words, text, description=text[:240], extra={"type": kind})
        if STAT_WORDS.search(text) and re.search(r"\d", numtext):
            m = re.search(r"\d+(?:\.\d+)?\s?%?", numtext)
            if m and not any(m.start() < e and s < m.end() for s, e in used):
                add("number", m.group(0).strip(), page, a, b, words, text, description=text[:240], extra={"type": "statistic"})
        if len(text) < 260:
            for m in YEAR_RX.finditer(numtext):
                if not any(m.start() < e and s < m.end() for s, e in used + dspans):
                    add("number", m.group(0), page, a, b, words, text, description=text[:240], extra={"type": "year"})
        # ---- academic
        for rx in DEF_PATTERNS:
            m = rx.search(text)
            if m and len(text) < 450:
                term = (m.groupdict().get("t") or text[:50]).strip(" ,.")
                if 2 <= len(term) <= 60:
                    add("definition", term, page, a, b, words, text, description=text[:300], color="blue")
                    break
        if FORMULA_RX.search(text) and len(text) < 140 and re.search(r"[A-Za-zͰ-Ͽ]\s*(?:\(.*?\))?\s*[=≈]", text) and not re.search(r"\b(?:the|is|are|was|were)\b.{0,40}\b(?:the|of)\b", text, re.I):
            add("formula", text[:120], page, a, b, words, text, description="Formula / equation")
        if OBJECTIVE.search(text): add("objective", text[:160], page, a, b, words, text, description=text[:300], color="yellow")
        if METHOD.search(text) and not OBJECTIVE.search(text): add("methodology", text[:160], page, a, b, words, text, description=text[:300], color="yellow")
        if FINDING.search(text): add("finding", text[:160], page, a, b, words, text, description=text[:300], color="green")
        if CONCLUSION.search(text): add("conclusion", text[:160], page, a, b, words, text, description=text[:300], color="green")
        # ---- actionable
        if ACTION.search(text) and 20 <= len(text) <= 320:
            sub = "required_document" if REQ_DOC.search(text) else "warning" if WARNING.search(text) else "instruction"
            add("action", text[:160], page, a, b, words, text, description=text[:300], extra={"type": sub}, color="red" if sub == "warning" else "yellow")

    # ---- key points: extractive sentence scoring by document term frequency (no model, no invention)
    if doc_tf:
        for page, a, b, text in page_sentences:
            if not (40 <= len(text) <= 300):
                continue
            ts = list(_terms(text))
            if len(ts) < 5:
                continue
            score = sum(doc_tf[t] for t in set(ts)) / (len(ts) ** 0.8)
            sent_scores.append((score, page, a, b, text))
        for _, page, a, b, text in sorted(sent_scores, key=lambda x: -x[0])[: MAX_PER_KIND["key_point"]]:
            add("key_point", text[:160], page, a, b, page["words"], text, description=text, color="yellow")
    return out


def _entity(seen: dict, etype: str, name: str, page, a, b, words, text, add):
    if len(name) < 3:
        return
    key = (etype, name.lower())
    if key in seen:
        seen[key] += 1
        return
    seen[key] = 1
    add("entity", name, page, a, b, words, text, description=etype, extra={"type": etype})
