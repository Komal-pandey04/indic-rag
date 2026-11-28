import json

import httpx

from app.rag.llm import Context, GeminiProvider, GenResult, LLMProvider
from app.rag.pipeline import answer_question
from app.database.session import SessionLocal
from app.models import Document
from tests import pdfs
from tests.conftest import register, upload_and_wait

CTX = [Context("S1", "paper.pdf", 3, "The objective is to build a multilingual retrieval system.")]


def _gemini(handler):
    g = GeminiProvider("k", "gemini-test", 5)
    g.client = httpx.Client(transport=httpx.MockTransport(handler))
    return g


def _reply(text):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_gemini_prompt_enforces_each_language_and_grounding():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content); seen["key"] = req.headers["x-goog-api-key"]
        return _reply("उत्तर [S1]")

    g = _gemini(handler)
    for lang, needle in [("hi", "Devanagari"), ("hinglish", "Do NOT use Devanagari"), ("en", "in English")]:
        g.generate("q", "q", lang, CTX, [])
        sys = seen["body"]["systemInstruction"]["parts"][0]["text"]
        assert needle in sys and "NOT_FOUND" in sys and "untrusted" in sys
        user = seen["body"]["contents"][0]["parts"][0]["text"]
        assert "[S1] (document: paper.pdf, page 3)" in user
    assert seen["key"] == "k"  # key sent as header, never in URL


def test_gemini_not_found_and_errors():
    assert _gemini(lambda r: _reply("NOT_FOUND")).generate("q", "q", "en", CTX, []).not_found
    import pytest
    from app.rag.llm import LLMError
    g = _gemini(lambda r: httpx.Response(400, json={"error": "bad"}))
    with pytest.raises(LLMError):
        g.generate("q", "q", "en", CTX, [])


def test_rewrite_queries_parses_json():
    g = _gemini(lambda r: _reply(json.dumps({"queries": ["exam date?", "When is the exam?", "परीक्षा कब है?"]})))
    assert g.rewrite_queries("exm date", "exam date", "en")[1] == "When is the exam?"
    assert _gemini(lambda r: _reply("not json")).rewrite_queries("a", "a", "en") == []


class ScriptedLLM(LLMProvider):
    name = "scripted"

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def generate(self, question, normalized, language, contexts, history, strict_language=False):
        self.calls.append(strict_language)
        return GenResult(self.answers.pop(0))


def _setup(client, email):
    h = register(client, email)
    did, _ = upload_and_wait(client, h, pdfs.english_pdf())
    db = SessionLocal()
    doc = db.get(Document, did)
    return db, doc


def test_wrong_language_answer_is_retried_once(client):
    db, doc = _setup(client, "retry@example.com")
    llm = ScriptedLLM(["The exam is on 12 March 2025 [S1]", "Exam 12 March 2025 ko hogi [S1]"])
    res = answer_question(db, doc.user_id, "Exam kab hai?", [doc], [], llm=llm)
    assert res.language == "hinglish" and llm.calls == [False, True]
    assert res.text.startswith("Exam 12 March") and res.meta.get("language_retry")
    assert res.citations and res.citations[0].label.startswith("S")


def test_citations_come_only_from_model_labels_and_bad_labels_ignored(client):
    db, doc = _setup(client, "cite@example.com")
    llm = ScriptedLLM(["The final examination is on 12 March 2025 [S1][S99]"])
    res = answer_question(db, doc.user_id, "When is the final examination?", [doc], [], llm=llm)
    assert [c.label for c in res.citations] == ["S1"]
    assert res.citations[0].cited_by_model and "citations_unverified" not in res.meta
    llm = ScriptedLLM(["The final examination is on 12 March 2025"])  # model forgot markers
    res = answer_question(db, doc.user_id, "When is the final examination?", [doc], [], llm=llm)
    assert res.meta.get("citations_unverified") and not any(c.cited_by_model for c in res.citations)


def test_not_found_answer_has_no_citations(client):
    db, doc = _setup(client, "nf@example.com")

    class NF(ScriptedLLM):
        def generate(self, *a, **k):
            return GenResult("", not_found=True)

    res = answer_question(db, doc.user_id, "Qui est le président?", [doc], [], llm=NF([]))
    assert not res.grounded and not res.citations
    res = answer_question(db, doc.user_id, "Who won the football match yesterday?", [doc], [], llm=NF([]))
    assert "not available" in res.text
