"""Language identification and query normalization for English / Hindi / Romanized Hinglish."""
from __future__ import annotations

import re

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
TOKEN = re.compile(r"[\wऀ-ॿ]+(?:[.,][\d]+)?", re.UNICODE)

# Common Romanized-Hindi function words / question words (lowercase). Used for detection only.
HINGLISH_MARKERS = {
    "kya", "kaise", "kitna", "kitni", "kitne", "kab", "kaun", "kahan", "kyun", "kyu", "ke", "ki", "ka",
    "ko", "se", "mein", "me", "hai", "hain", "ho", "hota", "hoti", "hote", "chahiye", "chahie", "liye",
    "lie", "milega", "milegi", "milta", "nahi", "nahin", "aur", "ya", "agar", "toh", "to", "mujhe",
    "kaisa", "wala", "wali", "karna", "karni", "kare", "sakta", "sakte", "sakti", "bhi", "tak", "par",
}

# Hinglish/Hindi -> English policy vocabulary. This produces a *normalized variant*, which the
# experiments compare against the original query; it is not applied blindly.
LEXICON = {
    "kitna": "how much", "kitni": "how much", "kitne": "how many", "chahiye": "required",
    "kaise": "how", "kab": "when", "kaun": "who", "kya": "what", "milega": "get", "milegi": "get",
    "liye": "for", "nahi": "not", "agar": "if", "sakta": "can", "sakte": "can", "sakti": "can",
    "chhatravritti": "scholarship", "scholarshp": "scholarship", "scholarshipp": "scholarship",
    "hostal": "hostel", "refnd": "refund", "placment": "placement", "attendence": "attendance",
    "cgpa": "cgpa", "renew": "renewal", "fees": "fee", "fee": "fee",
    "छात्रवृत्ति": "scholarship", "पात्रता": "eligibility", "छात्रावास": "hostel",
    "वापसी": "refund", "प्लेसमेंट": "placement", "उपस्थिति": "attendance", "नियम": "rules",
    "शुल्क": "fee", "खेल": "sports", "इंटर्नशिप": "internship", "परीक्षा": "examination",
    "न्यूनतम": "minimum", "अधिकतम": "maximum", "क्या": "what", "कैसे": "how", "कब": "when",
    "कितना": "how much", "कितने": "how many",
}


def identify_language(text: str) -> str:
    """Return 'hi' (Devanagari), 'hinglish' (Romanized Hindi markers), or 'en'."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    if sum(1 for c in letters if _DEVANAGARI.match(c)) / len(letters) > 0.3:
        return "hi"
    toks = [t.lower() for t in TOKEN.findall(text)]
    hits = sum(1 for t in toks if t in HINGLISH_MARKERS)
    # >=2 markers, or 1 marker in a short query, avoids flagging English "to"/"me"/"ho"
    strong = {"kya", "kaise", "kitna", "kitni", "kitne", "chahiye", "hai", "hain", "nahi", "liye", "mein"}
    if hits >= 2 or any(t in strong for t in toks):
        return "hinglish"
    return "en"


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN.findall(text)]


VOCAB: set[str] = set()  # lowercase corpus words; set once at startup via set_vocab(), used only for typo correction


def set_vocab(words) -> None:
    """Register the corpus vocabulary so misspelled query words can be matched to words that really occur."""
    VOCAB.clear()
    VOCAB.update(w for w in words if w.isascii() and w.isalpha() and len(w) >= 4)


def correct_token(low: str) -> str:
    """Fix a likely typo ('schlorship' -> 'scholarship') by closest match to the lexicon or corpus vocabulary.
    Only unknown, ASCII, 5+ letter words are touched, with a strict similarity cutoff, so real words are left alone."""
    if (not VOCAB or len(low) < 5 or not low.isascii() or not low.isalpha()
            or low in LEXICON or low in VOCAB or low in STOPWORDS):
        return low
    import difflib

    cands = [k for k in LEXICON if k.isascii() and k.isalpha()] + list(VOCAB)
    # typos change length by at most 1 and keep the same first or last letter; this protects real words
    # such as 'france' (-> 'face') from being "corrected" into unrelated corpus words
    cands = [c for c in cands if abs(len(c) - len(low)) <= 1 and (c[0] == low[0] or c[-1] == low[-1])]
    m = difflib.get_close_matches(low, cands, n=1, cutoff=0.8)
    return m[0] if m else low


def normalize_query(text: str) -> str:
    """Lowercase, fix likely typos (needs set_vocab), map known Hindi/Hinglish terms to English policy terms.
    Numbers, dates and percentages are preserved untouched."""
    out = []
    for t in TOKEN.findall(text):
        low = correct_token(t.lower())
        out.append(LEXICON.get(low, low))
    return " ".join(out)


def query_variants(text: str) -> dict[str, str]:
    """Variants evaluated in experiments: original vs normalized. (Translation variant is added by
    the optional IndicTrans2 hook, only if experiments justify it.)"""
    return {"original": text, "normalized": normalize_query(text)}


LEXICON.update({
    # acronyms / alternate names used by students -> wording used in the documents
    "posh": "sexual harassment", "retained": "retention", "retain": "retention", "retention": "retention", "ufm": "unfair means", "fees": "fee",
    "criteria": "eligibility", "renew": "renewal", "renewal": "renewal", "refunds": "refund",
    "withdrawal": "withdraw", "attendance": "attendance", "marks": "marks", "grade": "grade",
    # Hindi (Devanagari)
    "मानदंड": "eligibility", "आवश्यकता": "requirement", "प्रक्रिया": "procedure", "शिकायत": "complaint",
    "नवीनीकरण": "renewal", "रिफंड": "refund", "छात्र": "student", "उत्तर": "answer", "पुस्तिका": "sheet",
    "छात्रवृत्ति": "scholarship", "प्लेसमेंट": "placement", "नीति": "policy", "अंक": "marks",
    "हॉस्टल": "hostel", "वापस": "refund", "यौन": "sexual", "उत्पीड़न": "harassment", "अनुचित": "unfair",
    "साधन": "means", "अवधि": "period", "समय": "time", "सीजीपीए": "cgpa", "प्रतिशत": "percent",
    # Hinglish spellings
    "chatravritti": "scholarship", "scholarship": "scholarship", "hostal": "hostel", "rules": "rules",
    "niyam": "rules", "shikayat": "complaint", "pariksha": "examination", "khel": "sports",
})

# Generic words that carry no retrieval signal. English + Romanized Hindi + Devanagari function words.
STOPWORDS = set("""a an the of for to in on at is are was were be been and or what which who whom how when where why
does do did can could should would will may i my me we our you your it its this that these those with as by from if
not no any there their they about please tell give much many required require need needs policy rule rules criteria
bata batao bataiye sakte sakta sakti ho hai hain hoga hogi kya kaise kab kaun kahan kyun kyu ke ki ka ko se mein me
par tak bhi aur ya toh to liye lie wala wali karna karni kare mujhe college university bennett
mrko mko mjhe muje ye yeh ky h bta btao btana btaye kr kro karo krna
के की का को में से है हैं था थी क्या कैसे कब कौन लिए और या पर तक भी एक यह वह मुझे कृपया बताइए बताओ सकते
""".split())


# --- Devanagari expansion: everyday Hindi words and Devanagari spellings of English loanwords -> English policy terms ---
LEXICON.update({
    "फीस": "fee", "प्रोफेसर": "professor", "प्रैक्टिस": "practice", "ट्यूशन": "tuition", "स्कूल": "school",
    "सिंगल": "single", "गर्ल": "girl", "चाइल्ड": "child", "मैच": "match", "खिलाड़ी": "player", "टूर्नामेंट": "tournament",
    "टीम": "team", "मैनेजर": "manager", "रिपोर्ट": "report", "डिग्री": "degree", "लॉ": "law", "जेंडर": "gender",
    "नेशनल": "national", "इंटर": "inter", "ऑफ": "of", "मिनट": "minutes", "समिति": "committee", "आंतरिक": "internal",
    "प्रवेश": "admission", "सूचना": "notice", "नोटिस": "notice", "अनुमति": "permission", "मंजूरी": "approval",
    "सत्र": "session", "शैक्षणिक": "academic", "शर्तें": "conditions", "शर्त": "condition", "मानक": "standards",
    "निर्णय": "decision", "राशि": "amount", "सजा": "punishment", "दंड": "penalty", "दर्ज": "register", "नष्ट": "destroyed",
    "छूट": "waiver", "वर्ष": "year", "साल": "year", "दिन": "day", "दिनों": "days", "कारण": "reason", "स्थान": "place",
    "प्रतियोगिताओं": "competitions", "प्रतियोगिता": "competition", "छात्रों": "students", "छात्र": "student",
    "छात्रा": "student", "विद्यार्थी": "student", "विद्यार्थियों": "students", "शिक्षण": "teaching", "लागू": "applicable",
    "जारी": "issued", "रखने": "maintain", "पास": "pass", "फेल": "fail", "अंक": "marks", "परीक्षा": "examination",
    "उपस्थिति": "attendance", "छात्रवृत्ति": "scholarship", "छात्रावास": "hostel", "शुल्क": "fee", "रिफंड": "refund",
    "वापसी": "refund", "निकासी": "withdrawal", "नियम": "rules", "नीति": "policy", "अवकाश": "leave", "छुट्टी": "leave",
    "शिकायत": "complaint", "उत्पीड़न": "harassment", "अनुशासनात्मक": "disciplinary", "कार्रवाई": "action",
    "आवंटन": "allotment", "रद्द": "cancelled", "पुस्तकालय": "library", "जुर्माना": "fine", "प्रतिशत": "percent",
    "कितना": "how much", "कितनी": "how much", "कितने": "how many", "कब": "when", "कहाँ": "where", "कौन": "who",
    "क्या": "what", "क्यों": "why", "कैसे": "how", "प्रक्रिया": "procedure", "आवेदन": "application", "योग्यता": "eligibility",
    "पात्रता": "eligibility", "प्लेसमेंट": "placement", "इंटर्नशिप": "internship", "अनुसंधान": "research",
    "शोध": "research", "प्रकाशन": "publication", "साहित्यिक चोरी": "plagiarism", "चोरी": "plagiarism",
    "नकल": "cheating", "अनुचित": "unfair", "साधन": "means", "रैगिंग": "ragging", "वाहन": "vehicle", "पार्किंग": "parking",
    "आईडी": "id", "कार्ड": "card", "बिजली": "electricity", "मेस": "mess", "भोजन": "food", "अभिभावक": "parent",
    "माता-पिता": "parents", "अतिथि": "guest", "आगंतुक": "visitor", "खेल": "sports", "कोच": "coach",
})
STOPWORDS.update({
    "यदि", "तो", "होता", "हो", "होती", "होने", "करने", "चाहिए", "मिलती", "मिलता", "मिले", "मिलेगा", "मिलेगी", "शुरू",
    "पहले", "बाद", "कोई", "जाता", "जाती", "जाए", "गए", "पूरी", "करनी", "सकता", "सकती", "करता", "न", "जरूरी", "देने",
    "देता", "माना", "रखी", "किए", "किया", "किन", "होगा", "होगी", "तहत", "पाने", "वाले", "जा", "सी", "लेता", "से", "का",
    "की", "के", "में", "को", "है", "हैं", "और", "या", "पर", "कि", "यह", "वह", "एक", "भी", "ही", "तक", "लिए", "द्वारा",
    "था", "थी", "थे", "रहे", "रहा", "रही", "कर", "करें", "करना", "ले", "दे", "देना", "होना", "सकते", "वे", "इस", "उस",
})


def stem(t: str) -> str:
    """Very light plural stemmer so 'cups' matches 'cup' and 'years' matches 'year'."""
    if t.isdigit() or not t.isascii() or len(t) <= 3:
        return t
    if t.endswith("ies"):
        return t[:-3] + "y"
    if t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def strip_stopwords(text: str) -> str:
    """Drop generic words before lexical retrieval; keeps the original if everything would be dropped."""
    kept = [t for t in tokenize(text) if t not in STOPWORDS]
    return " ".join(kept) if kept else text


def prepare_query(text: str, normalize: bool | None = None) -> tuple[str, bool]:
    """Auto mode (normalize=None): normalize Hindi/Hinglish queries only. Returns (query, was_normalized).
    This is a lexicon mapping, not machine translation; the experiments script compares it with the original query."""
    if normalize is None:
        normalize = identify_language(text) in ("hi", "hinglish")
    return (normalize_query(text) if normalize else text), bool(normalize)
