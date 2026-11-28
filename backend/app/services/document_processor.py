"""Background document pipeline: extract -> OCR -> chunk -> embed -> index -> insights."""
import logging
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import delete

from app.core.config import get_settings
from app.database import session as dbs
from app.embeddings.providers import get_embedder
from app.extraction.insights import extract_insights
from app.models import Document, DocumentChunk, DocumentPage, ExtractedInsight
from app.pdf_processing.chunker import chunk_page
from app.pdf_processing.extractor import PDFError, extract_all
from app.retrieval import vector_store
from app.services.storage import get_storage

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="doc-proc")
_WORD = re.compile(r"[A-Za-z]{4,}|[ऀ-ॿ]{3,}")


def submit(document_id: str):
    """Queue processing. Swap for Celery/RQ + Redis when you need a separate worker fleet."""
    return _pool.submit(process_document, document_id)


def _set(db, doc, **kw):
    for k, v in kw.items():
        setattr(doc, k, v)
    db.commit()


def process_document(document_id: str):
    s = get_settings()
    db = dbs.SessionLocal()
    doc = db.get(Document, document_id)
    if not doc:
        db.close(); return
    t0 = time.monotonic()
    try:
        _set(db, doc, status="processing", progress=0.02, error=None, warnings=[])
        # clean any previous run (re-processing)
        vector_store.delete_document(doc.embedding_collection, doc.id)
        for m in (DocumentChunk, DocumentPage, ExtractedInsight):
            db.execute(delete(m).where(m.document_id == doc.id))
        db.commit()

        data = get_storage().get(doc.storage_key)
        last = [0.0]

        def prog(f):
            if f - last[0] >= 0.05:
                last[0] = f
                doc.progress = 0.05 + 0.55 * f
                db.commit()

        meta, pages = extract_all(data, on_progress=prog, deadline_s=s.processing_timeout_s)
        warnings = []
        failed = 0
        for p in pages:
            if p.method == "failed":
                failed += 1
            if p.error:
                warnings.append(f"Page {p.number}: {p.error}")
            if p.method == "ocr":
                warnings.append(f"Page {p.number}: scanned page, text recognised with OCR (may contain recognition errors)")
            db.add(DocumentPage(document_id=doc.id, page_number=p.number, width=p.width, height=p.height, text=p.text,
                                words=p.words, method=p.method, error=p.error))
        db.commit()
        if failed > len(pages) / 2:
            raise PDFError(f"Text extraction failed on {failed} of {len(pages)} pages. See warnings for details.")
        if not any(p.words for p in pages):
            raise PDFError("No readable text was found in this PDF" + ("" if s.ocr_enabled else " (OCR is disabled)") + ".")

        # chunks
        chunk_rows = []
        for p in pages:
            for c in chunk_page(p.number, p.words, s.chunk_chars, start_index=len(chunk_rows)):
                chunk_rows.append(DocumentChunk(document_id=doc.id, user_id=doc.user_id, page_number=c.page_number,
                                                chunk_index=c.index, text=c.text, word_start=c.word_start, word_end=c.word_end))
        db.add_all(chunk_rows)
        db.commit()
        _set(db, doc, progress=0.7)

        # embeddings
        emb = get_embedder()
        vecs = emb.embed_documents([c.text for c in chunk_rows])
        vector_store.upsert(emb.collection, emb.dim, [c.id for c in chunk_rows], vecs,
                            [{"user_id": doc.user_id, "document_id": doc.id, "page_number": c.page_number} for c in chunk_rows])
        _set(db, doc, progress=0.88, embedding_collection=emb.collection)

        # vocabulary for contextual spelling correction
        tf = Counter(w.lower() for p in pages for w in _WORD.findall(p.text))
        vocab = [w for w, n in tf.most_common(6000)]

        # insights
        insights = extract_insights([{"number": p.number, "width": p.width, "height": p.height, "words": p.words} for p in pages])
        for i in insights:
            db.add(ExtractedInsight(document_id=doc.id, kind=i["kind"], label=i["label"], normalized=i.get("normalized"),
                                    description=i.get("description", ""), page_number=i["page_number"], source_text=i["source_text"],
                                    rects=i["rects"], color=i["color"], extra=i.get("extra") or {}))
        _set(db, doc, page_count=len(pages), doc_metadata=meta, vocab=vocab, warnings=warnings, status="indexed", progress=1.0)
        log.info("indexed document %s: %d pages, %d chunks, %d insights in %.1fs", doc.id, len(pages), len(chunk_rows), len(insights), time.monotonic() - t0)
    except PDFError as e:
        db.rollback(); _fail(db, document_id, str(e))
    except Exception as e:
        log.exception("processing failed for %s", document_id)
        db.rollback(); _fail(db, document_id, f"Processing failed: {e}")
    finally:
        db.close()


def _fail(db, document_id, msg):
    doc = db.get(Document, document_id)
    if doc:
        doc.status, doc.error = "failed", msg
        db.commit()
