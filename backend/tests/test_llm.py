"""LLM layer tests. All network calls are faked: these check our logic, not Google's service."""
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from indicrag import llm
from indicrag.data import chunk_pages
from indicrag.rag import answer_question
from indicrag.retrieval import BM25Retriever

PAGES = [{"document_id": "p", "document_name": "Placement-Policy.pdf", "page_number": 2,
          "page_text": "Students must have a minimum CGPA of 6.5 to be eligible for placement."}]


class FakeResp:
    def __init__(self, payload): self.b = json.dumps(payload).encode()
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "INDICRAG_LLM_PROVIDER", "INDICRAG_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)


def test_provider_selection(monkeypatch):
    assert llm.provider() == "none" and not llm.configured()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    assert llm.provider() == "anthropic"
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    assert llm.provider() == "gemini" and llm.configured()      # Gemini wins in auto mode
    monkeypatch.setenv("INDICRAG_LLM_PROVIDER", "none")
    assert not llm.configured()


def test_old_claude_model_name_is_not_sent_to_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("INDICRAG_LLM_MODEL", "claude-sonnet-5-5")
    assert llm.model_name() == llm.DEFAULT_MODEL["gemini"]
    monkeypatch.setenv("INDICRAG_LLM_MODEL", "my-gemini-model")
    assert llm.model_name() == "my-gemini-model"


def test_gemini_request_shape_and_parse(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET")
    seen = {}

    def fake(req, timeout):
        seen.update(url=req.full_url, key=req.get_header("X-goog-api-key"), body=json.loads(req.data), timeout=timeout)
        return FakeResp({"candidates": [{"content": {"parts": [{"text": "The minimum CGPA is 6.5 [D1]."}]}}]})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake)
    out = llm.generate("SYS", "USER")
    assert out == "The minimum CGPA is 6.5 [D1]."
    assert seen["url"].endswith(":generateContent") and "SECRET" not in seen["url"] and seen["key"] == "SECRET"
    assert seen["body"]["system_instruction"]["parts"][0]["text"] == "SYS" and seen["timeout"] == 30


def test_http_errors_become_readable_messages(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET")

    def boom(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b'{"error":{"message":"model not found"}}'))

    monkeypatch.setattr(llm.urllib.request, "urlopen", boom)
    with pytest.raises(llm.LLMError) as e:
        llm.generate("s", "u")
    assert "404" in str(e.value) and "model not found" in str(e.value) and "SECRET" not in str(e.value)


def test_blocked_or_empty_reply_is_an_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda r, timeout: FakeResp({"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(llm.LLMError, match="SAFETY"):
        llm.generate("s", "u")


def test_llm_failure_falls_back_to_extractive_and_reports_reason(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setattr(llm.urllib.request, "urlopen",
                        lambda r, timeout: (_ for _ in ()).throw(urllib.error.URLError("offline")))
    ch = chunk_pages(PAGES, 50, 10)
    q = "What is the minimum CGPA for placement?"
    a = answer_question(q, BM25Retriever(ch).search(q, 3))
    assert a.answerable and a.generator == "extractive" and "6.5" in a.answer
    assert "offline" in a.llm_error


def test_llm_answer_is_used_and_citations_validated(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda r, timeout: FakeResp(
        {"candidates": [{"content": {"parts": [{"text": "Minimum CGPA is 6.5 [D1]. Invented claim [D7]."}]}}]}))
    ch = chunk_pages(PAGES, 50, 10)
    q = "What is the minimum CGPA for placement?"
    a = answer_question(q, BM25Retriever(ch).search(q, 3))
    assert a.generator == "llm" and a.llm_error == "" and a.unverified_citations == ["D7"]
    assert a.citations[0]["page"] == 2


def test_query_cache_hits_and_skips_llm_errors(monkeypatch):
    from fastapi.testclient import TestClient
    from indicrag import api
    api._CACHE.clear()
    c = TestClient(api.app)
    body = {"question": "What is the attendance requirement?", "method": "bm25"}
    assert c.post("/query", json=body).json()["cached"] is False
    assert c.post("/query", json=body).json()["cached"] is True
    api._CACHE.clear()
    monkeypatch.setattr(api, "_query_uncached", lambda q: {"llm_error": "boom", "answer": "x"})
    assert c.post("/query", json=body).json()["cached"] is False
    assert len(api._CACHE) == 0


def test_out_of_scope_uses_general_fallback_and_is_labelled(monkeypatch):
    from fastapi.testclient import TestClient
    from indicrag import api
    api._CACHE.clear()
    monkeypatch.setattr(api.llm, "configured", lambda: True)
    monkeypatch.setattr(api.llm, "generate", lambda s, u: "Paris is the capital of France.")
    r = TestClient(api.app).post("/query", json={"question": "What is the capital of France?", "method": "bm25"}).json()
    assert r["answerable"] is False and r["citations"] == []
    assert r["general_answer"].startswith("Paris") and r["speech_text"].startswith("Not from the university documents")
    monkeypatch.setenv("INDICRAG_GENERAL_FALLBACK", "0")
    api._CACHE.clear()
    assert TestClient(api.app).post("/query", json={"question": "What is the capital of France?", "method": "bm25"}).json()["general_answer"] == ""
