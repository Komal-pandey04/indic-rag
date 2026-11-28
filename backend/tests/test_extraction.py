from app.extraction.dates import find_dates
from app.extraction.insights import extract_insights
from app.pdf_processing.chunker import chunk_page
from app.pdf_processing.text_utils import rects_for_words, sentence_spans
from app.retrieval.hybrid import soft_overlap


def W(text, y=10):
    return [[i * 10, y, i * 10 + 9, y + 10, w] for i, w in enumerate(text.split())]


def test_dates_english_hindi_ambiguity_and_missing_year():
    d = {x["as_written"]: x for x in find_dates("Exam 25/12/2025, also 12/03/2025 and 15 March, 20 March 2025, १२ मार्च २०२५, 3/4/25")}
    assert d["25/12/2025"]["normalized"] == "2025-12-25"
    assert d["12/03/2025"]["normalized"] is None and "ambiguous" in d["12/03/2025"]["note"]
    assert d["15 March"]["normalized"] is None and d["15 March"]["partial"] == "03-15"   # year never inferred
    assert d["20 March 2025"]["normalized"] == "2025-03-20"
    assert d["१२ मार्च २०२५"]["normalized"] == "2025-03-12"
    assert d["3/4/25"]["normalized"] is None


def test_impossible_dates_ignored():
    assert find_dates("on 31 February 2025") == []


def test_insight_kinds_and_pages():
    text = ("Dr. Anil Kumar of the Department of Physics at Delhi University announced the exam on 12 March 2025. "
            "Students must submit the assignment by 20 March 2025. Entropy is defined as a measure of disorder. "
            "The accuracy was 92.5% in 2023. Results show that the model outperforms baselines.")
    res = extract_insights([{"number": 4, "width": 600, "height": 800, "words": W(text)}])
    kinds = {r["kind"] for r in res}
    assert {"date", "entity", "number", "definition", "finding", "action"} <= kinds
    assert all(r["page_number"] == 4 and r["source_text"] and r["rects"] for r in res)
    assert next(r for r in res if r["kind"] == "definition")["color"] == "blue"
    assert next(r for r in res if r["kind"] == "date")["color"] == "red"
    assert next(r for r in res if r["kind"] == "finding")["color"] == "green"


def test_sentence_split_respects_abbreviations():
    spans = sentence_spans(W("Dr. Rao works at IIT. The exam is on Monday. Fig. 3 shows results."))
    assert len(spans) == 3


def test_chunks_stay_inside_one_page_and_cover_all_words():
    words = W("Alpha beta gamma delta. " * 100)
    ch = chunk_page(7, words, 300)
    assert len(ch) > 3 and all(c.page_number == 7 for c in ch)
    assert ch[0].word_start == 0 and ch[-1].word_end == len(words)


def test_rects_are_normalized_fractions():
    r = rects_for_words(W("one two three"), 0, 3, 100, 100)
    assert len(r) == 1 and 0 <= r[0][0] <= 1 and r[0][2] > 0


def test_soft_overlap():
    assert soft_overlap({"exam", "date"}, {"examination", "dates"}) == 1.0
    assert soft_overlap({"exam"}, {"cat"}) == 0.0


def test_qdrant_client_is_a_thread_safe_singleton(tmp_path, monkeypatch):
    """Regression: parallel document processing used to open the embedded Qdrant folder twice and fail."""
    import threading
    from app.retrieval import vector_store

    monkeypatch.setattr(vector_store, "_client", None)
    monkeypatch.setattr(vector_store.get_settings(), "qdrant_path", str(tmp_path / "q"))
    monkeypatch.setattr(vector_store.get_settings(), "qdrant_url", "")
    seen, errors = [], []

    def go():
        try:
            seen.append(vector_store.get_client())
        except Exception as e:  # pragma: no cover
            errors.append(e)

    ts = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not errors and len({id(c) for c in seen}) == 1
    monkeypatch.setattr(vector_store, "_client", None)
