"""FastAPI app. Run: uvicorn indicrag.api:app --reload  (from backend/)"""
from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager
import os
from collections import OrderedDict
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import llm
from .config import settings
from .data import chunk_pages, load_pages
from .models import registry_status
from .nlp import identify_language, prepare_query, set_vocab, tokenize
from .rag import answer_question
from .retrieval import build_retrievers
from .speech_text import to_speech_text

@asynccontextmanager
async def lifespan(_app):
    state()  # load corpus, indexes and the typo-correction vocabulary before the first request
    yield


app = FastAPI(title="IndicRAG-QA", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?", allow_methods=["*"], allow_headers=["*"])

METHODS = ("tfidf", "bm25", "charngram", "dense", "hybrid")


@lru_cache(maxsize=1)
def state():
    pages = load_pages(settings.data_dir / settings.pages_file)
    chunks = chunk_pages(pages, settings.chunk_words, settings.chunk_overlap)
    try:
        retrievers = build_retrievers(chunks, settings.dense_model, settings.index_dir)
    except Exception:  # dense stack unavailable -> lexical-only; reported via /health
        retrievers = build_retrievers(chunks, None)
    set_vocab({w for c in chunks for w in tokenize(c.chunk_text)})  # enables typo correction in queries
    return pages, chunks, retrievers


class QueryIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    method: str = "hybrid"
    top_k: int = Field(5, ge=1, le=10)
    use_normalized: bool | None = None  # None = auto (normalize Hindi/Hinglish only)


def _retriever(method: str):
    r = state()[2]
    if method not in r:
        raise HTTPException(400, f"method '{method}' unavailable; available: {sorted(r)}")
    return r[method]


@app.get("/health")
def health():
    pages, chunks, r = state()
    return {"status": "ok", "pages": len(pages), "chunks": len(chunks), "methods": sorted(r),
            "dense_model": settings.dense_model if "dense" in r else None,
            "llm_configured": llm.configured(), "llm_provider": llm.provider(),
            "llm_model": llm.model_name() if llm.configured() else None}


@app.get("/llm/check")
def llm_check():
    """Diagnose the LLM setup: is a key visible, is the model valid for it, does a tiny call work. Never returns the key."""
    return llm.check()


@app.get("/models")
def list_models(kind: str | None = None):
    """Model registry with local download status, estimated memory and the last REAL evaluation (or null)."""
    return registry_status(kind)


@app.get("/documents")
def documents():
    pages = state()[0]
    docs: dict[str, dict] = {}
    for p in pages:
        d = docs.setdefault(p["document_id"], {"document_id": p["document_id"], "document_name": p["document_name"],
                                               "pages": 0, "ocr_pages": 0, "pending_review": 0})
        d["pages"] += 1
        d["ocr_pages"] += p["extraction_method"].lower().startswith("ocr")
        d["pending_review"] += p["manual_review_status"] != "verified"
    return list(docs.values())


def _log_unanswered(question: str, reason: str) -> None:
    """Knowledge-gap log: questions the corpus could not answer, so the team knows which documents to add.
    Stores question text only (no user identifiers). Delete data/logs/ to clear."""
    try:
        d = settings.data_dir / "logs"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "unanswered.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "question": question, "reason": reason},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


@app.get("/gaps")
def gaps(limit: int = 100):
    """Most recent unanswered questions (knowledge gaps)."""
    f = settings.data_dir / "logs" / "unanswered.jsonl"
    if not f.exists():
        return []
    lines = f.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(l) for l in lines]


_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_CACHE_MAX = int(os.environ.get("INDICRAG_CACHE_SIZE", 256))


@app.post("/query")
def query(q: QueryIn):
    """Repeat questions are served from a small LRU cache (saves retrieval and, mainly, the LLM call).
    Answers that hit an LLM error are never cached, so a fixed key/network is picked up immediately."""
    key = (q.question.strip().lower(), q.method, q.top_k, q.use_normalized)
    if _CACHE_MAX > 0 and key in _CACHE:
        _CACHE.move_to_end(key)
        return {**_CACHE[key], "cached": True}
    out = _query_uncached(q)
    if _CACHE_MAX > 0 and not out["llm_error"]:
        _CACHE[key] = out
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)
    return {**out, "cached": False}


GENERAL_SYSTEM = (
    "You answer general-knowledge questions for a university student. ALWAYS answer in clear, concise English, whatever "
    "language the question uses. The question was NOT found in the Bennett University policy documents. If it asks for "
    "Bennett University-specific facts (fees, dates, rules, names, contacts, deadlines), do NOT guess: say you cannot "
    "verify it and suggest contacting the university office. Otherwise answer from general knowledge in at most 6 "
    "sentences, and say so plainly if you are unsure. Never invent citations or document references."
)


def _general_fallback(question: str) -> tuple[str, str]:
    """Out-of-scope questions go to the LLM (Gemini). Returns (answer, error). Disabled with INDICRAG_GENERAL_FALLBACK=0."""
    if os.environ.get("INDICRAG_GENERAL_FALLBACK", "1") == "0" or not llm.configured():
        return "", ""
    try:
        return llm.generate(GENERAL_SYSTEM, question).strip(), ""
    except Exception as e:
        return "", str(e)[:300]


def _query_uncached(q: QueryIn):
    text, normalized = prepare_query(q.question, q.use_normalized)
    res = _retriever(q.method).search(text, q.top_k)
    ans = answer_question(q.question, res)
    general, general_error = "", ""
    if not ans.answerable:
        _log_unanswered(q.question, ans.evidence.reason)
        general, general_error = _general_fallback(q.question)
    return {
        "language": identify_language(q.question), "answer_language": "en", "query_used": text, "normalized": normalized, "answer": ans.answer, "answerable": ans.answerable,
        "generator": ans.generator, "llm_error": ans.llm_error, "method": ans.method, "citations": ans.citations,
        "unverified_citations": ans.unverified_citations,
        "evidence_check": {"sufficient": ans.evidence.sufficient, "reason": ans.evidence.reason,
                           "term_coverage": ans.evidence.term_coverage, "conflicts": ans.evidence.conflicts},
        "passages": [{"rank": h.rank, "score": h.score, "document": h.chunk.document_name,
                      "page": h.chunk.page_number, "text": h.chunk.chunk_text} for h in res.hits],
        "latency_ms": res.latency_ms,
        "general_answer": general, "general_error": general_error,  # NOT from the documents; UI labels it
        "speech_text": to_speech_text(("Not from the university documents. " + general) if general else ans.answer),  # separate from `answer`, which is never modified
    }


@app.post("/retrieve/compare")
def compare(q: QueryIn):
    out = {}
    for m, r in state()[2].items():
        res = r.search(prepare_query(q.question, q.use_normalized)[0], q.top_k)
        out[m] = {"latency_ms": res.latency_ms,
                  "hits": [{"rank": h.rank, "score": h.score, "document": h.chunk.document_name,
                            "page": h.chunk.page_number} for h in res.hits]}
    return out
