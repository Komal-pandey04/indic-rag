"""Hybrid retrieval: dense (Qdrant) + BM25, fused with reciprocal rank fusion, then reranked."""
import logging
import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.embeddings.providers import get_embedder
from app.models import Document, DocumentChunk
from app.multilingual.lexicon import DEVANAGARI_DIGITS, EN_STOP, HINDI_STOP, HINGLISH_FUNCTION
from app.retrieval import vector_store

log = logging.getLogger(__name__)
_TOK = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOK.findall(text.lower().translate(DEVANAGARI_DIGITS)) if t not in EN_STOP and t not in HINDI_STOP and t not in HINGLISH_FUNCTION]


@dataclass
class Hit:
    chunk: DocumentChunk
    score: float
    dense: float = 0.0
    bm25: float = 0.0
    doc_name: str = ""


def retrieve(db: Session, user_id: str, docs: list[Document], queries: list[str], top_k: int = 6, candidates: int = 20) -> list[Hit]:
    """queries: [normalized query, optional cross-lingual rewrites]. All are searched; results fused."""
    doc_ids = [d.id for d in docs]
    names = {d.id: d.filename for d in docs}
    chunks = db.execute(select(DocumentChunk).where(DocumentChunk.document_id.in_(doc_ids), DocumentChunk.user_id == user_id)).scalars().all()
    if not chunks:
        return []
    by_id = {c.id: c for c in chunks}

    rank_lists: list[list[str]] = []
    dense_scores: dict[str, float] = {}
    emb = get_embedder()
    _reembed_stale(db, emb, docs, chunks)
    for q in queries:
        # dense (only against documents indexed with the current embedding model)
        coll = emb.collection
        if any(d.embedding_collection == coll for d in docs):
            res = vector_store.search(coll, emb.embed_query(q), user_id, [d.id for d in docs if d.embedding_collection == coll], candidates)
            rank_lists.append([cid for cid, _ in res if cid in by_id])
            for cid, sc in res:
                dense_scores[cid] = max(dense_scores.get(cid, -1), sc)
    # BM25 over all selected chunks
    tokenized = [tokenize(c.text) for c in chunks]
    bm25_scores: dict[str, float] = {}
    if any(tokenized):
        bm = BM25Okapi([t or ["∅"] for t in tokenized])
        for q in queries:
            qt = tokenize(q)
            if not qt:
                continue
            sc = bm.get_scores(qt)
            order = sorted(range(len(chunks)), key=lambda i: -sc[i])[:candidates]
            rank_lists.append([chunks[i].id for i in order if sc[i] > 0])
            for i in order:
                if sc[i] > 0:
                    bm25_scores[chunks[i].id] = max(bm25_scores.get(chunks[i].id, 0), float(sc[i]))
    fused: dict[str, float] = {}
    for rl in rank_lists:
        for r, cid in enumerate(rl):
            fused[cid] = fused.get(cid, 0) + 1.0 / (60 + r)
    ordered = sorted(fused, key=lambda c: -fused[c])[: max(top_k * 3, 12)]
    hits = [Hit(by_id[c], fused[c], dense_scores.get(c, 0.0), bm25_scores.get(c, 0.0), names[by_id[c].document_id]) for c in ordered]
    hits = rerank(queries[0], hits)[:top_k]
    # Broad questions ("what is this document about / its objective / summary") rarely share words with the text,
    # and keyword search can come back empty. Fall back to the opening chunks of each document (title, intro).
    if len(hits) < top_k and (not hits or any(is_overview_query(q) for q in queries)):
        seen = {h.chunk.id for h in hits}
        per_doc: dict[str, list[DocumentChunk]] = {}
        for c in sorted(chunks, key=lambda c: (c.document_id, c.chunk_index)):
            per_doc.setdefault(c.document_id, []).append(c)
        rnd = 0
        while len(hits) < top_k and any(rnd < len(v) for v in per_doc.values()):
            for did in doc_ids:
                lst = per_doc.get(did, [])
                if rnd < len(lst) and lst[rnd].id not in seen and len(hits) < top_k:
                    seen.add(lst[rnd].id)
                    hits.append(Hit(lst[rnd], 0.0, doc_name=names[did]))
            rnd += 1
    return hits


_OVERVIEW = re.compile(
    r"\b(objective|objectives|aim|aims|purpose|about|summar\w*|overview|gist|abstract|conclusion|topic|main\s+(idea|point|goal)|"
    r"uddeshya|uddeshy|saar|saransh|nishkarsh|baare|bare)\b|उद्देश्य|सारांश|निष्कर्ष|बारे|मुख्य", re.I)


def is_overview_query(q: str) -> bool:
    return bool(_OVERVIEW.search(q or ""))


def _reembed_stale(db: Session, emb, docs: list[Document], chunks: list[DocumentChunk]):
    """Documents indexed with an older embedding model (e.g. the offline hashing fallback, before a Gemini key was
    added) are invisible to dense search. Re-embed their chunks into the current collection on first use."""
    for d in docs:
        if d.embedding_collection == emb.collection:
            continue
        cs = [c for c in chunks if c.document_id == d.id]
        if not cs:
            continue
        try:
            vecs = emb.embed_documents([c.text for c in cs])
            vector_store.upsert(emb.collection, emb.dim, [c.id for c in cs], vecs,
                                [{"user_id": d.user_id, "document_id": d.id, "page_number": c.page_number} for c in cs])
            old, d.embedding_collection = d.embedding_collection, emb.collection
            db.flush()
            try:
                vector_store.delete_document(old, d.id)
            except Exception:
                pass
            log.info("re-embedded document %s into %s", d.id, emb.collection)
        except Exception as e:
            log.warning("re-embedding skipped for %s: %s", d.id, e)


_reranker = None


def rerank(query: str, hits: list[Hit]) -> list[Hit]:
    """Cross-encoder rerank when RERANKER_MODEL is configured (needs sentence-transformers); otherwise a light
    lexical coverage boost on top of the fused score."""
    from app.core.config import get_settings

    s = get_settings()
    global _reranker
    if s.reranker_model and hits:
        try:
            if _reranker is None:
                from sentence_transformers import CrossEncoder
                _reranker = CrossEncoder(s.reranker_model)
            sc = _reranker.predict([(query, h.chunk.text) for h in hits])
            for h, v in zip(hits, sc):
                h.score = float(v)
            return sorted(hits, key=lambda h: -h.score)
        except Exception:
            pass
    qt = set(tokenize(query))
    if not qt:
        return hits
    for h in hits:
        ct = set(tokenize(h.chunk.text))
        h.score = h.score * (1 + 0.5 * len(qt & ct) / len(qt))
    return sorted(hits, key=lambda h: -h.score)


def soft_overlap(query_terms: set, text_terms: set, min_len: int = 4) -> float:
    """Fraction of query terms matched by a text term exactly or by a shared prefix (exam ~ examination, date ~ dates)."""
    if not query_terms:
        return 0.0
    hit = 0
    for q in query_terms:
        if q in text_terms or any(len(q) >= min_len and len(s) >= min_len and (s.startswith(q) or q.startswith(s)) for s in text_terms):
            hit += 1
    return hit / len(query_terms)
