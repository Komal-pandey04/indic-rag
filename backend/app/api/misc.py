from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.serializers import conversation_out
from app.core.config import get_settings
from app.core.security import limiter
from app.database.session import get_db
from app.models import Conversation, Document, ExtractedInsight, User
from app.multilingual.detect import detect_language
from app.voice import stt

router = APIRouter(tags=["misc"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


@router.get("/api/voice/capabilities")
def voice_caps(user: User = Depends(get_current_user)):
    return {"server_stt": stt.provider_name() != "none", "provider": stt.provider_name()}


@router.post("/api/voice/transcribe")
async def transcribe(file: UploadFile = File(...), lang_hint: str | None = Form(None), user: User = Depends(get_current_user)):
    limiter.check(f"voice:{user.id}", get_settings().rate_limit_chat_per_min)
    data = await file.read()
    if not data or len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "Audio is empty or larger than 15 MB")
    try:
        text_ = stt.transcribe(data, file.content_type or "audio/webm", lang_hint)
    except stt.STTUnavailable as e:
        raise HTTPException(501, str(e))
    except Exception as e:
        raise HTTPException(502, f"Speech recognition failed: {e}")
    if not text_:
        raise HTTPException(422, "No speech was recognised. Please try again.")
    d = detect_language(text_)
    return {"text": text_, "language": d.language, "confidence": d.confidence}


@router.get("/api/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n_docs = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user.id))
    n_idx = db.scalar(select(func.count()).select_from(Document).where(Document.user_id == user.id, Document.status == "indexed"))
    n_conv = db.scalar(select(func.count()).select_from(Conversation).where(Conversation.user_id == user.id))
    recent_docs = db.execute(select(Document).where(Document.user_id == user.id).order_by(func.coalesce(Document.last_opened_at, Document.created_at).desc()).limit(5)).scalars().all()
    recent_conv = db.execute(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(5)).scalars().all()
    rows = db.execute(select(ExtractedInsight, Document.filename).join(Document, Document.id == ExtractedInsight.document_id)
                      .where(Document.user_id == user.id, ExtractedInsight.kind == "date", ExtractedInsight.normalized.is_not(None))
                      .order_by(ExtractedInsight.normalized)).all()
    today = date.today().isoformat()
    dates = [{"label": i.label, "normalized": i.normalized, "document_id": i.document_id, "document": fn, "page_number": i.page_number,
              "category": (i.extra or {}).get("category"), "description": i.description} for i, fn in rows]
    upcoming = [d for d in dates if d["normalized"] >= today][:8] or dates[:8]
    return {"documents": n_docs, "indexed_documents": n_idx, "conversations": n_conv,
            "recent_documents": [{"id": d.id, "filename": d.filename, "status": d.status, "page_count": d.page_count} for d in recent_docs],
            "recent_conversations": [conversation_out(c) for c in recent_conv], "important_dates": upcoming}
