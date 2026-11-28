import pytest

from app.multilingual.detect import check_output_language, detect_language, resolve_language
from app.multilingual.normalize import normalize_query

DETECT = [
    ("What is the main objective of this research paper?", "en"),
    ("इस रिसर्च पेपर का मुख्य उद्देश्य क्या है?", "hi"),
    ("Is research paper ka main objective kya hai?", "hinglish"),
    ("Whn is exam date?", "en"),
    ("Exm ki date kya h?", "hinglish"),
    ("Assigment ki last date?", "hinglish"),
    ("Imp dates btao", "hinglish"),
    ("Reserch ka objctive kya h", "hinglish"),
    ("What is the importent conclution?", "en"),
    ("Research paper का objective क्या है?", "hi"),   # code-mixed Hindi
    ("Do the exam dates change?", "en"),
]


@pytest.mark.parametrize("text,lang", DETECT)
def test_detect(text, lang):
    assert detect_language(text).language == lang


def test_short_message_keeps_conversation_language():
    assert resolve_language("ok", "hinglish").language == "hinglish"
    assert resolve_language("What is the exam date?", "hinglish").language == "en"  # real switch is honoured


NORM = [  # table from the product spec
    ("Whn is exam date?", "When is exam date?"),
    ("Exm ki date kya h?", "Exam ki date kya hai?"),
    ("Assigment ki last date?", "Assignment ki last date?"),
    ("Imp dates btao", "Important dates batao"),
    ("Reserch ka objctive kya h", "Research ka objective kya hai"),
    ("What is the importent conclution?", "What is the important conclusion?"),
]


@pytest.mark.parametrize("raw,expected", NORM)
def test_normalize_spec_examples(raw, expected):
    r = normalize_query(raw)
    assert r.normalized == expected
    assert r.original == raw  # original never overwritten


def test_normalizer_leaves_correct_text_and_protects_data():
    for q in ["Is research paper ka main objective kya hai?", "What is BM25 in Qdrant?", "Exam on 12/03/2025 kab hai?",
              "What did Dr. Sharma say about 92.5% accuracy?"]:
        r = normalize_query(q)
        assert r.normalized == q and not r.corrections, (q, r.corrections)


def test_document_vocabulary_is_used_for_context():
    r = normalize_query("what is the tokenizr", doc_vocab={"tokenizer", "retrieval"})
    assert "tokenizer" in r.normalized


def test_ambiguous_question_asks_for_clarification():
    r = normalize_query("kya hai")
    assert r.needs_clarification and r.clarification
    assert normalize_query("what is it?").needs_clarification


@pytest.mark.parametrize("text,lang,ok", [
    ("इस पेपर का उद्देश्य बहुभाषी प्रणाली विकसित करना है [S1]", "hi", True),
    ("The objective is to build a system [S1]", "hi", False),
    ("Is paper ka objective system develop karna hai [S1]", "hinglish", True),
    ("इस पेपर का उद्देश्य है", "hinglish", False),
    ("The paper's objective is a retrieval system.", "hinglish", False),
    ("The paper's objective is a retrieval system.", "en", True),
    ("पेपर का उद्देश्य बहुभाषी प्रणाली है", "en", False),
])
def test_output_language_check(text, lang, ok):
    assert check_output_language(text, lang) is ok


@pytest.mark.parametrize("q", [
    "Project report submit karne ki last date kya hai?",
    "Isme kitne chapters hain aur unka naam kya hai?",
    "Fees kitni hai aur kab tak jama karni hai?",
    "Main findings kya nikli hain?",
    "Conclusion me kya likha hai",
    "Registration karne ke liye kaun se documents chahiye?",
    "Assignment jama karna zaruri hai kya?",
])
def test_correct_hinglish_is_never_rewritten(q):
    """Regression: 'jama'->'java', 'tak'->'take', 'karne'->'kare' used to happen."""
    from app.multilingual.detect import detect_language
    from app.multilingual.normalize import normalize_query
    n = normalize_query(q, detect_language(q))
    assert n.language == "hinglish" and n.normalized == q and not n.corrections
