"""Tests for the model registry, metrics, dense/rerank plumbing (with a stand-in for sentence-transformers) and benchmark
converters. These verify CODE behaviour. They say nothing about how good bge-m3 etc. are on the real corpus."""
import json
import math
import subprocess
import sys
import types
import zlib
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from indicrag import models
from indicrag.benchmarks import miracl_retrieval, squad_retrieval
from indicrag.data import chunk_pages
from indicrag.evaluation import evaluate_retriever, hit_at_k, ndcg_at_k, page_ranking, recall_at_k, reciprocal_rank
from indicrag.retrieval import (BM25Retriever, DenseRetriever, HybridRetriever, RerankedRetriever, TfidfRetriever, _Reranker,
                                format_qwen_rerank_prompt)

PAGES = [
    {"document_id": "pl", "document_name": "Placement.pdf", "page_number": 1, "page_text": "Minimum CGPA of 6 is required for placement eligibility."},
    {"document_id": "ho", "document_name": "Hostel.pdf", "page_number": 1, "page_text": "Hostel refund is 50 percent till the seventh day of withdrawal."},
    {"document_id": "ho", "document_name": "Hostel.pdf", "page_number": 2, "page_text": "Sports charges refund for day scholars is pro rata."},
]


def corpus():
    return chunk_pages(PAGES, 50, 10)


# ------------------------------------------------------------------ registry
def test_registry_contains_requested_models():
    for k in ("bge-m3", "qwen3-embedding-0.6b", "multilingual-e5-large-instruct", "bge-reranker-v2-m3", "qwen3-reranker-0.6b", "qwen3-4b"):
        assert k in models.REGISTRY
    assert models.REGISTRY["bge-m3"].hf_id == "BAAI/bge-m3"


def test_instruction_formats_apply_to_queries_only():
    e5, qw, bge = (models.REGISTRY[k] for k in ("multilingual-e5-large-instruct", "qwen3-embedding-0.6b", "bge-m3"))
    assert e5.format_query("hello").startswith("Instruct: ") and e5.format_query("hello").endswith("Query: hello")
    assert qw.format_query("hello").endswith("Query:hello")
    assert bge.format_query("hello") == "hello"
    assert e5.format_doc("doc") == "doc" and qw.format_doc("doc") == "doc"


def test_resolve_by_key_hf_id_and_adhoc():
    assert models.resolve("BAAI/bge-m3").key == "bge-m3"
    assert models.resolve("bge-m3").hf_id == "BAAI/bge-m3"
    adhoc = models.resolve("someorg/some-model")
    assert adhoc.hf_id == "someorg/some-model" and adhoc.format_query("q") == "q"


def test_status_is_local_only_and_never_invents_evaluation():
    st = models.registry_status("embedding")
    assert len(st) == 4 and all(isinstance(s["downloaded"], bool) for s in st)
    assert models.REGISTRY["qwen3-4b"].est_memory_gb("int4") < models.REGISTRY["qwen3-4b"].est_memory_gb("fp16")
    assert all(s["last_evaluation"] is None or "overall" in s["last_evaluation"] for s in st)


# ------------------------------------------------------------------ metrics
def test_ndcg_recall_hit_mrr():
    ranked = [("a", 1), ("b", 1), ("c", 1)]
    assert ndcg_at_k(ranked, ("a", 1)) == 1.0
    assert ndcg_at_k(ranked, ("b", 1)) == pytest.approx(1 / math.log2(3))
    assert ndcg_at_k(ranked, ("z", 1)) == 0.0
    gold = {("a", 1), ("c", 1)}
    assert recall_at_k(ranked, gold, 1) == 0.5 and recall_at_k(ranked, gold, 3) == 1.0
    assert hit_at_k(ranked, gold, 1) == 1.0 and reciprocal_rank(ranked, {("c", 1)}) == pytest.approx(1 / 3)
    assert ndcg_at_k(ranked, gold, 3) == pytest.approx((1 + 1 / 2) / (1 + 1 / math.log2(3)))


def test_page_ranking_dedupes_chunks_from_one_page():
    ch = chunk_pages([dict(PAGES[0], page_text=" ".join(["Placement CGPA rule sentence number %d." % i for i in range(40)]))], 20, 5)
    assert len(ch) > 2
    res = BM25Retriever(ch).search("placement CGPA", 10)
    assert len(res.hits) > 1 and len(page_ranking(res.hits)) == 1


def test_evaluate_handles_cross_page_gold_and_skips_unanswerable():
    ch = corpus()
    qs = [{"question": "hostel refund withdrawal", "expected_document": "Hostel.pdf", "expected_page": 1, "answerable_status": "answerable",
           "language": "en", "question_type": "direct", "difficulty": "easy", "extra_evidence": [{"page": 2}]},
          {"question": "cricket", "answerable_status": "unanswerable", "language": "en"}]
    out = evaluate_retriever(BM25Retriever(ch), qs)
    assert out["overall"]["n"] == 1 and out["overall"]["hit@1"] == 1.0
    assert 0 < out["overall"]["recall@1"] <= 1.0 and out["by_type"]["direct"]["n"] == 1 and "ndcg@10" in out["overall"]


# ------------------------------------------------------------------ hybrid / weights / rerank
def test_hybrid_records_original_and_fused_ranks():
    ch = corpus()
    h = HybridRetriever(ch, [TfidfRetriever(ch), BM25Retriever(ch)])
    top = h.search("hostel refund withdrawal", 3).hits[0]
    assert top.detail["fused_rank"] == 1 and set(top.detail["original_ranks"]) == {"tfidf", "bm25"}


def test_zero_weight_member_is_ignored():
    ch = corpus()
    tf, bm = TfidfRetriever(ch), BM25Retriever(ch)
    q = "minimum CGPA placement"
    fused = HybridRetriever(ch, [tf, bm], weights=[0.0, 1.0]).search(q, 3)
    assert [h.chunk.chunk_id for h in fused.hits] == [h.chunk.chunk_id for h in bm.search(q, 3).hits if h.score > 0][:len(fused.hits)]


class ReverseReranker(_Reranker):
    def score_pairs(self, pairs):
        return list(range(len(pairs)))  # the LAST candidate scores highest


def test_reranker_reorders_only_the_candidate_pool():
    ch = corpus()
    first = BM25Retriever(ch)
    base = first.search("refund", 20).hits
    rr = RerankedRetriever(first, ReverseReranker(), pool=2).search("refund", 5)
    assert len(rr.hits) == 2 and rr.method.endswith("+rerank")
    assert rr.hits[0].chunk.chunk_id == first.search("refund", 2).hits[-1].chunk.chunk_id
    assert rr.hits[0].detail["original_rank"] == 2 and len(base) >= 2


def test_qwen_rerank_prompt_layout():
    p = format_qwen_rerank_prompt("Q?", "D.", "find it")
    assert p.startswith("<|im_start|>system") and "<Instruct>: find it\n<Query>: Q?\n<Document>: D." in p
    assert p.endswith("<think>\n\n</think>\n\n")


# ------------------------------------------------------------------ dense with a stand-in model
class FakeST:
    calls: list = []

    def __init__(self, name, device=None, **kw):
        self.name = name

    def encode(self, texts, normalize_embeddings=True, batch_size=8, show_progress_bar=False):
        FakeST.calls.append(list(texts))
        out = np.zeros((len(texts), 64))
        for i, t in enumerate(texts):
            for tok in t.lower().replace(":", " ").split():
                out[i, zlib.crc32(tok.encode()) % 64] += 1
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def test_dense_uses_instruction_on_queries_and_caches_documents(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeST))
    FakeST.calls.clear()
    ch = corpus()
    d1 = DenseRetriever(ch, "multilingual-e5-large-instruct", tmp_path)
    assert len(FakeST.calls) == 1 and not any(t.startswith("Instruct:") for t in FakeST.calls[0])  # docs: no instruction
    res = d1.search("hostel refund", 2)
    assert FakeST.calls[-1][0].startswith("Instruct: ") and res.hits
    FakeST.calls.clear()
    d2 = DenseRetriever(ch, "multilingual-e5-large-instruct", tmp_path)  # second build -> cache hit, no document encoding
    assert FakeST.calls == []
    d2.search("hostel refund", 2)
    assert len(FakeST.calls) == 1 and len(FakeST.calls[0]) == 1
    DenseRetriever(ch, "bge-m3", tmp_path)  # different model -> different cache entry
    assert len(FakeST.calls) == 2


# ------------------------------------------------------------------ benchmark converters
def _squad(lang_ctx, lang_q):
    return {"data": [{"paragraphs": [
        {"context": lang_ctx[0], "qas": [{"id": "q1", "question": lang_q[0], "answers": []}]},
        {"context": lang_ctx[1], "qas": [{"id": "q2", "question": lang_q[1], "answers": []}]}]}]}


def test_squad_retrieval_cross_lingual_alignment_and_misalignment(tmp_path):
    en, hi = tmp_path / "en.json", tmp_path / "hi.json"
    en.write_text(json.dumps(_squad(["Paris is in France.", "Rome is in Italy."], ["Where is Paris?", "Where is Rome?"])), encoding="utf-8")
    hi.write_text(json.dumps(_squad(["पेरिस फ्रांस में है।", "रोम इटली में है।"], ["पेरिस कहाँ है?", "रोम कहाँ है?"])), encoding="utf-8")
    chunks, qs = squad_retrieval(hi, en, "xq")  # Hindi questions, English passages
    assert [c.chunk_text for c in chunks] == ["Paris is in France.", "Rome is in Italy."]
    assert qs[1]["question"] == "रोम कहाँ है?" and (qs[1]["expected_document"], qs[1]["expected_page"]) == ("xq-a000", 2)
    bad = _squad(["x", "y"], ["a", "b"])
    bad["data"][0]["paragraphs"][1]["qas"][0]["id"] = "other"
    (tmp_path / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        squad_retrieval(hi, tmp_path / "bad.json")


def test_miracl_converter_subsamples_but_keeps_all_relevant(tmp_path):
    (tmp_path / "topics.tsv").write_text("10\tक्या है?\n11\twhat?\n", encoding="utf-8")
    (tmp_path / "qrels.tsv").write_text("10 Q0 d3 1\n10 Q0 d4 0\n11 Q0 d9 1\n", encoding="utf-8")
    (tmp_path / "corpus.jsonl").write_text("\n".join(json.dumps({"docid": f"d{i}", "title": "t", "text": f"text {i}"}) for i in range(12)), encoding="utf-8")
    chunks, qs = miracl_retrieval(tmp_path / "topics.tsv", tmp_path / "qrels.tsv", tmp_path / "corpus.jsonl", max_negatives=2)
    texts = [c.chunk_text for c in chunks]
    assert "t text 3" in texts and "t text 9" in texts and len(chunks) == 4
    assert len(qs) == 2 and all(q["expected_page"] >= 1 for q in qs)


# ------------------------------------------------------------------ seed dataset
def test_seed_dataset_builds_validates_and_never_claims_verification():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_seed_dataset.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    rows = [json.loads(l) for l in open(ROOT / "data/eval/seed_all.jsonl", encoding="utf-8")]
    assert {r["reviewer_status"] for r in rows} == {"draft"}
    splits = {}
    for r in rows:
        splits.setdefault(r["base_id"], set()).add(r["split"])
    assert all(len(s) == 1 for s in splits.values()), "variants of one question must share a split (leakage)"
    assert {r["language"] for r in rows} == {"en", "hi", "hinglish"}
    dev = {r["base_id"] for r in rows if r["split"] == "dev"}
    test = {r["base_id"] for r in rows if r["split"] == "test"}
    assert dev and test and not dev & test


def test_models_endpoint_lists_registry_without_loading_data():
    from fastapi.testclient import TestClient
    from indicrag.api import app
    r = TestClient(app).get("/models")
    assert r.status_code == 200 and {m["key"] for m in r.json()} >= {"bge-m3", "qwen3-reranker-0.6b"}
    assert TestClient(app).get("/models", params={"kind": "reranker"}).json()[0]["kind"] == "reranker"


# ---- review workflow + safe archive extraction (added 2026-11-15) ----
import io
import zipfile

import pytest

from indicrag.benchmarks import safe_extract_zip
from indicrag.review import apply_decisions, build_review_rows, validate_decisions


def _rows():
    mk = lambda lang, q: dict(question_id=f"X01-{lang}", base_id="X01", split="dev", question=q, language=lang,
                              expected_answer="100%", expected_document="D.pdf", expected_page=1, evidence_text="100% before",
                              extra_evidence=[], answerable_status="answerable", question_type="numerical",
                              difficulty="easy", reviewer_status="draft")
    return [mk("en", "q en"), mk("hi", "q hi"), mk("hinglish", "q hg")]


def test_review_sheet_has_one_row_per_group_with_all_languages():
    s = build_review_rows(_rows())
    assert len(s) == 1 and s[0]["q_hi"] == "q hi" and s[0]["page_image"].endswith("D_p1.png")


def test_untouched_rows_stay_draft_and_decision_requires_reviewer():
    out, summ = apply_decisions(_rows(), [])
    assert summ["verified"] == 0 and all(r["reviewer_status"] == "draft" for r in out)
    assert validate_decisions([{"base_id": "X01", "base_decision": "ok", "en_decision": "ok"}])


def test_verified_only_when_base_and_own_wording_accepted():
    d = [{"base_id": "X01", "reviewer": "Asha", "base_decision": "fix", "fixed_answer": "50%",
          "en_decision": "ok", "hi_decision": "fix", "fixed_q_hi": "नया प्रश्न", "hg_decision": ""}]
    out, summ = apply_decisions(_rows(), d, now="t")
    st = {r["language"]: r for r in out}
    assert st["en"]["reviewer_status"] == "verified" and st["en"]["expected_answer"] == "50%"
    assert st["hi"]["reviewer_status"] == "verified" and st["hi"]["question"] == "नया प्रश्न"
    assert st["hinglish"]["reviewer_status"] == "draft" and "reviewer" not in st["hinglish"]
    assert summ == {"verified": 2, "rejected": 0, "still_draft": 1}


def test_rejecting_base_rejects_all_variants_and_bad_values_are_errors():
    out, _ = apply_decisions(_rows(), [{"base_id": "X01", "reviewer": "A", "base_decision": "reject"}])
    assert {r["reviewer_status"] for r in out} == {"rejected"}
    assert validate_decisions([{"base_id": "X01", "reviewer": "A", "base_decision": "yes"}])
    assert validate_decisions([{"base_id": "X01", "reviewer": "A", "base_decision": "ok", "hi_decision": "fix"}])


def test_zip_path_traversal_is_blocked(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.txt", "x")
    with pytest.raises(ValueError):
        safe_extract_zip(bad, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("dev/a.json", "{}")
    assert (tmp_path / "ok" / "dev" / "a.json").resolve() in [p.resolve() for p in safe_extract_zip(good, tmp_path / "ok")]
