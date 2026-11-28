"""End-to-end RAG: detect language -> normalize -> retrieve -> grounded generation -> citations + highlights."""
import logging
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, DocumentPage
from app.multilingual.detect import check_output_language, resolve_language
from app.multilingual.i18n import t
from app.multilingual.normalize import normalize_query
from app.rag.highlight import highlight_for_chunk
from app.rag.llm import Context, GenResult, LLMError, LLMProvider, get_llm, sanitize_context
from app.retrieval.hybrid import Hit, retrieve

log = logging.getLogger(__name__)
LABEL_RX = re.compile(r"\[S(\d+)\]")


@dataclass
class CitationOut:
    label: str
    document_id: str
    document_name: str
    chunk_id: str
    page_number: int
    passage: str
    rects: list
    color: str
    score: float
    cited_by_model: bool = True


@dataclass
class RagResult:
    text: str
    language: str
    normalized_query: str
    corrections: list
    citations: list[CitationOut] = field(default_factory=list)
    grounded: bool = True
    needs_clarification: bool = False
    provider: str = ""
    meta: dict = field(default_factory=dict)


def answer_question(db: Session, user_id: str, question: str, docs: list[Document], history: list[tuple[str, str]],
                    previous_language: str | None = None, language_override: str | None = None,
                    llm: LLMProvider | None = None, previous_query: str | None = None) -> RagResult:
    llm = llm or get_llm()
    det = resolve_language(question, previous_language)
    if language_override in ("en", "hi", "hinglish"):
        det.language = language_override
    lang = det.language
    vocab = {w for d in docs for w in (d.vocab or [])}
    nq = normalize_query(question, det, vocab)
    base_meta = {"detected_language": lang, "script": nq.script, "language_confidence": round(det.confidence, 2)}

    if nq.needs_clarification:
        return RagResult(nq.clarification, lang, nq.normalized, nq.corrections, grounded=False, needs_clarification=True,
                         provider=llm.name, meta=base_meta)

    queries = [nq.normalized]
    if len(nq.content_terms) < 3 and previous_query:  # short follow-up: add context from previous question
        queries.append(f"{previous_query} {nq.normalized}")
    if re.search(r"\btarike\b", nq.normalized, re.I):
        queries.append(re.sub(r"\btarike\b", "tarikh dates", nq.normalized, flags=re.I))
    try:
        for q in llm.rewrite_queries(question, nq.normalized, lang):  # cross-lingual query expansion (Gemini only)
            if q not in queries:
                queries.append(q)
    except Exception as e:
        log.warning("rewrite skipped: %s", e)

    hits = retrieve(db, user_id, docs, queries, top_k=6)
    if not hits:
        return RagResult(t("not_found", lang), lang, nq.normalized, nq.corrections, grounded=False, provider=llm.name, meta=base_meta)

    contexts, injected = [], False
    for i, h in enumerate(hits, 1):
        _, flagged = sanitize_context(h.chunk.text)
        injected |= flagged
        contexts.append(Context(f"S{i}", h.doc_name, h.chunk.page_number, h.chunk.text))
    if injected:
        base_meta["prompt_injection_flagged"] = True

    try:
        gen: GenResult = llm.generate(question, nq.normalized, lang, contexts, history)
        if not gen.not_found and not check_output_language(gen.text, lang):
            log.info("answer language mismatch for target=%s, retrying once", lang)
            gen2 = llm.generate(question, nq.normalized, lang, contexts, history, strict_language=True)
            base_meta["language_retry"] = True
            if gen2.not_found or check_output_language(gen2.text, lang):
                gen = gen2
            else:
                base_meta["language_check"] = "failed"
    except LLMError as e:
        log.error("LLM error: %s", e)
        return RagResult(t("llm_error", lang), lang, nq.normalized, nq.corrections, grounded=False, provider=llm.name,
                         meta={**base_meta, "error": str(e)})

    if gen.not_found:
        return RagResult(t("not_found", lang), lang, nq.normalized, nq.corrections, grounded=False, provider=llm.name, meta=base_meta)

    # citations: only labels the model actually used; if it used none, show retrieved passages flagged as such
    used = []
    for m in LABEL_RX.finditer(gen.text):
        n = int(m.group(1))
        if 1 <= n <= len(hits) and n not in used:
            used.append(n)
    cited_by_model = bool(used)
    if not used:
        used = list(range(1, min(len(hits), 2) + 1))
        base_meta["citations_unverified"] = True

    pages = {}
    for n in used:
        h = hits[n - 1]
        key = (h.chunk.document_id, h.chunk.page_number)
        if key not in pages:
            pages[key] = db.execute(select(DocumentPage).where(DocumentPage.document_id == key[0], DocumentPage.page_number == key[1])).scalar_one()
    cits = []
    for n in used:
        h = hits[n - 1]
        page = pages[(h.chunk.document_id, h.chunk.page_number)]
        rects, passage, color = highlight_for_chunk(page, h.chunk, nq.normalized, gen.text)
        cits.append(CitationOut(f"S{n}", h.chunk.document_id, h.doc_name, h.chunk.id, h.chunk.page_number, passage, rects, color,
                                round(h.score, 4), cited_by_model))
    return RagResult(gen.text, lang, nq.normalized, nq.corrections, cits, True, False, llm.name, base_meta)
