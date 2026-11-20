"""Tests run on a small SYNTHETIC corpus. They verify code behavior, not performance on the real policies."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from indicrag.data import chunk_pages
from indicrag.evaluation import abstention_metrics, exact_match, reciprocal_rank, token_f1
from indicrag.nlp import identify_language, normalize_query
from indicrag.rag import UNANSWERABLE_MSG, answer_question, validate_citations
from indicrag.retrieval import BM25Retriever, HybridRetriever, TfidfRetriever
from indicrag.speech_text import to_speech_text

PAGES = [
    {"document_id": "placement", "document_name": "Placement-Policy.pdf", "page_number": 2,
     "page_text": "Students must have a minimum CGPA of 6.5 to be eligible for placement. Students with active backlogs are not eligible."},
    {"document_id": "hostel", "document_name": "Hostel-Refund.pdf", "page_number": 1,
     "page_text": "Hostel fee refund is 50 percent if the student withdraws within 15 days of the semester start."},
    {"document_id": "sports", "document_name": "Sports-Policy.pdf", "page_number": 3,
     "page_text": "Sports scholarship requires representation at state level competitions and a minimum attendance of 75 percent."},
]


def corpus():
    return chunk_pages(PAGES, 50, 10)


def test_chunks_keep_source_metadata():
    for c in corpus():
        assert c.document_name.endswith(".pdf") and c.page_number >= 1
        assert c.source_reference == f"{c.document_name}, p.{c.page_number}"


def test_duplicate_chunks_removed():
    dup = PAGES + [dict(PAGES[0], page_number=9)]
    assert len(chunk_pages(dup, 50, 10)) == len(chunk_pages(PAGES, 50, 10))


def test_language_id():
    assert identify_language("What is the minimum attendance required?") == "en"
    assert identify_language("छात्रवृत्ति के लिए पात्रता क्या है?") == "hi"
    assert identify_language("Placement ke liye minimum CGPA kitna chahiye?") == "hinglish"


def test_normalization_preserves_numbers_and_maps_terms():
    n = normalize_query("Placement ke liye minimum CGPA kitna chahiye 6.5")
    assert "how much" in n and "required" in n and "6.5" in n
    assert "scholarship" in normalize_query("छात्रवृत्ति")


def test_lexical_retrievers_find_gold_page():
    ch = corpus()
    for R in (TfidfRetriever, BM25Retriever):
        top = R(ch).search("minimum CGPA for placement eligibility", 3).hits[0]
        assert top.chunk.document_id == "placement"


def test_hybrid_rrf_and_empty_query():
    ch = corpus()
    h = HybridRetriever(ch, [TfidfRetriever(ch), BM25Retriever(ch)])
    assert h.search("hostel refund withdraw", 3).hits[0].chunk.document_id == "hostel"
    assert h.search("   ", 3).hits == []


def test_supported_answer_has_valid_citations():
    ch = corpus()
    q = "What is the minimum CGPA for placement?"
    a = answer_question(q, BM25Retriever(ch).search(q, 3), use_llm=False)
    assert a.answerable and a.citations and not a.unverified_citations
    assert a.citations[0]["document"] == "Placement-Policy.pdf" and a.citations[0]["page"] == 2


def test_extractive_answer_excludes_off_topic_sentence():
    ch = corpus()
    q = "Placement ke liye minimum CGPA kitna chahiye?"
    a = answer_question(q, BM25Retriever(ch).search(q, 3), use_llm=False)
    assert "6.5" in a.answer and "attendance" not in a.answer
    assert {c["document"] for c in a.citations} == {"Placement-Policy.pdf"}


def test_out_of_corpus_question_abstains():
    ch = corpus()
    q = "Who won the cricket world cup in 2011 final match?"
    a = answer_question(q, BM25Retriever(ch).search(q, 3), use_llm=False)
    assert not a.answerable and a.answer == UNANSWERABLE_MSG


def test_fake_citation_is_flagged():
    from indicrag.rag import _label_evidence
    ch = corpus()
    _, labels = _label_evidence(BM25Retriever(ch).search("placement cgpa", 2))
    ok, bad = validate_citations("CGPA is 6.5 [D1]. Also something [D9].", labels)
    assert bad == ["D9"] and len(ok) == 1


def test_speech_text_keeps_numbers_and_drops_labels():
    s = to_speech_text("**Minimum CGPA is 6.5** [D1], see Placement-Policy.pdf p.2. Refund is 50%.")
    assert "[D1]" not in s and "*" not in s and "6.5" in s and "page 2" in s and "50 percent" in s


def test_metrics():
    assert reciprocal_rank([("a", 1), ("b", 2)], ("b", 2)) == 0.5
    assert exact_match("6.5 CGPA [D1]", "6.5 cgpa") == 1.0
    assert 0 < token_f1("minimum cgpa 6.5", "cgpa is 6.5") < 1
    m = abstention_metrics([{"answerable": False, "abstained": True}, {"answerable": False, "abstained": False},
                            {"answerable": True, "abstained": False}])
    assert m["precision"] == 1.0 and m["recall"] == 0.5 and m["false_answer_rate"] == 0.5


def test_unsupported_number_in_question_forces_abstention():
    ch = corpus()
    q = "What is the minimum CGPA for placement in 2011?"
    a = answer_question(q, BM25Retriever(ch).search(q, 3), use_llm=False)
    assert not a.answerable and "2011" in a.evidence.reason


def test_auto_normalization_only_for_hindi_and_hinglish():
    from indicrag.nlp import prepare_query
    assert prepare_query("What is the minimum CGPA?")[1] is False
    q, n = prepare_query("Scholarship renew kaise hoti hai?")
    assert n and "renewal" in q
    assert prepare_query("छात्रवृत्ति के लिए पात्रता क्या है?")[1] is True


def test_sol_is_not_mapped_to_a_guess():
    from indicrag.nlp import normalize_query
    assert normalize_query("SOL") == "sol"


def test_typo_correction_uses_corpus_vocabulary_and_leaves_real_words():
    from indicrag import nlp
    nlp.set_vocab({"scholarship", "criteria", "eligibility", "hostel", "refund"})
    try:
        n = nlp.normalize_query("mrko ye bta ki schlorship ka crieteria ky h")
        assert "scholarship" in n and "eligibility" in n          # criteria -> eligibility via lexicon
        assert nlp.normalize_query("hostel refund") == "hostel refund"
        assert nlp.correct_token("xylophone") == "xylophone"       # nothing close: unchanged
    finally:
        nlp.set_vocab(set())
    assert nlp.normalize_query("schlorship") == "schlorship"        # no vocab -> no guessing


def test_generation_prompt_forces_english_answers():
    from indicrag.rag import SYSTEM_PROMPT
    assert "ALWAYS write the answer in clear English" in SYSTEM_PROMPT
    assert "same language" not in SYSTEM_PROMPT
