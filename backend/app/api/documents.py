import csv
import io
import os
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_document
from app.core.config import get_settings
from app.core.security import limiter
from app.database.session import get_db
from app.models import Document, DocumentPage, ExtractedInsight, User
from app.pdf_processing.text_utils import rects_for_words
from app.retrieval import vector_store
from app.schemas.api import DocumentOut
from app.services import document_processor
from app.services.export import insights_pdf
from app.services.storage import get_storage

router = APIRouter(prefix="/api", tags=["documents"])


def _safe_name(name: str) -> str:
    name = os.path.basename(name or "document.pdf")
    name = re.sub(r"[\x00-\x1f]", "", name).strip() or "document.pdf"
    return name[:200]


@router.post("/documents/upload", response_model=list[DocumentOut], status_code=202)
async def upload(request: Request, files: list[UploadFile] = File(...), workspace: str = Form("default"),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    limiter.check(f"upload:{user.id}", s.rate_limit_upload_per_min)
    out = []
    limit = s.max_upload_mb * 1024 * 1024
    for f in files:
        name = _safe_name(f.filename)
        if not name.lower().endswith(".pdf"):
            raise HTTPException(415, f"{name}: only PDF files are accepted")
        if f.content_type not in ("application/pdf", "application/x-pdf", "application/octet-stream", None):
            raise HTTPException(415, f"{name}: unexpected content type {f.content_type}")
        buf, size = bytearray(), 0
        while chunk := await f.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, f"{name}: file exceeds the {s.max_upload_mb} MB limit")
            buf += chunk
        if not bytes(buf[:1024]).lstrip().startswith(b"%PDF-"):
            raise HTTPException(415, f"{name}: file content is not a PDF")
        doc = Document(user_id=user.id, filename=name, size_bytes=size, workspace=(workspace or "default")[:80], storage_key="", status="uploading")
        db.add(doc); db.flush()
        doc.storage_key = f"{user.id}/{doc.id}/{uuid.uuid4().hex}.pdf"
        get_storage().put(doc.storage_key, bytes(buf))
        doc.status = "processing"
        db.commit()
        document_processor.submit(doc.id)
        out.append(doc)
    return out


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(workspace: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    if workspace:
        q = q.where(Document.workspace == workspace)
    return db.execute(q).scalars().all()


@router.get("/workspaces")
def workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Document.workspace, func.count()).where(Document.user_id == user.id).group_by(Document.workspace)).all()
    return [{"name": n, "documents": c} for n, c in rows]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    doc.last_opened_at = datetime.now(timezone.utc)
    db.commit()
    return doc


@router.get("/documents/{document_id}/status")
def status(doc: Document = Depends(get_owned_document)):
    return {"id": doc.id, "status": doc.status, "progress": doc.progress, "error": doc.error, "warnings": doc.warnings}


@router.post("/documents/{document_id}/process", status_code=202)
def reprocess(doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    doc.status, doc.progress, doc.error = "processing", 0.0, None
    db.commit()
    document_processor.submit(doc.id)
    return {"id": doc.id, "status": doc.status}


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    get_storage().delete(doc.storage_key)
    vector_store.delete_document(doc.embedding_collection, doc.id)
    db.delete(doc); db.commit()


@router.get("/documents/{document_id}/file")
def download(doc: Document = Depends(get_owned_document)):
    data = get_storage().get(doc.storage_key)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{doc.id}.pdf"', "X-Content-Type-Options": "nosniff"})


@router.get("/documents/{document_id}/pages/{page_number}")
def get_page(page_number: int, doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    p = db.execute(select(DocumentPage).where(DocumentPage.document_id == doc.id, DocumentPage.page_number == page_number)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "Page not found")
    return {"page_number": p.page_number, "width": p.width, "height": p.height, "text": p.text, "method": p.method, "error": p.error}


@router.get("/documents/{document_id}/search")
def search_in_pdf(q: str = Query(min_length=2, max_length=200), doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    """Search inside the PDF; returns page numbers and highlight rects of exact word matches."""
    terms = [t.lower() for t in q.split()]
    results = []
    for p in db.execute(select(DocumentPage).where(DocumentPage.document_id == doc.id).order_by(DocumentPage.page_number)).scalars():
        ws = p.words
        low = [re.sub(r"^\W+|\W+$", "", w[4].lower()) for w in ws]
        rects = []
        for i in range(len(ws) - len(terms) + 1):
            if all(terms[j] in low[i + j] for j in range(len(terms))):
                rects += rects_for_words(ws, i, i + len(terms), p.width, p.height)
        if rects:
            results.append({"page_number": p.page_number, "rects": rects, "count": len(rects)})
    return {"query": q, "pages": results}


# ---------------------------------------------------------------- insights
def _insight_out(i: ExtractedInsight) -> dict:
    return {"id": i.id, "kind": i.kind, "label": i.label, "normalized": i.normalized, "description": i.description,
            "page_number": i.page_number, "source_text": i.source_text, "rects": i.rects, "color": i.color, "extra": i.extra}


@router.get("/documents/{document_id}/insights")
def insights(kind: str | None = None, doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    q = select(ExtractedInsight).where(ExtractedInsight.document_id == doc.id)
    if kind:
        q = q.where(ExtractedInsight.kind == kind)
    rows = db.execute(q.order_by(ExtractedInsight.page_number)).scalars().all()
    return {"document_id": doc.id, "status": doc.status, "insights": [_insight_out(r) for r in rows]}


@router.get("/documents/{document_id}/dates")
def dates(doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    rows = db.execute(select(ExtractedInsight).where(ExtractedInsight.document_id == doc.id, ExtractedInsight.kind == "date")).scalars().all()
    items = [_insight_out(r) for r in rows]
    dated = sorted([i for i in items if i["normalized"]], key=lambda i: i["normalized"])
    undated = [i for i in items if not i["normalized"]]
    return {"document_id": doc.id, "timeline": dated, "unresolved": undated}


@router.get("/insights/{document_id}/export")
def export(format: str = Query("csv", pattern="^(csv|pdf)$"), doc: Document = Depends(get_owned_document), db: Session = Depends(get_db)):
    rows = db.execute(select(ExtractedInsight).where(ExtractedInsight.document_id == doc.id).order_by(ExtractedInsight.kind, ExtractedInsight.page_number)).scalars().all()
    base = re.sub(r"[^\w\-]+", "_", os.path.splitext(doc.filename)[0])[:60] or "insights"
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["type", "label", "normalized", "page", "description", "source_text", "details"])
        for r in rows:
            w.writerow([r.kind, r.label, r.normalized or "", r.page_number, r.description, r.source_text, r.extra])
        return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{base}_insights.csv"'})
    return Response(insights_pdf(doc.filename, rows), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{base}_insights.pdf"'})
