import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.serializers import conversation_out, message_out
from app.core.config import get_settings
from app.core.security import limiter
from app.database.session import get_db
from app.models import Citation, Conversation, ConversationDocument, Document, Message, User
from app.multilingual.i18n import t
from app.rag.pipeline import RagResult, answer_question
from app.schemas.api import ChatIn, ConversationCreate, ConversationUpdate, FeedbackIn, RegenerateIn

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger(__name__)


def _owned_conversation(db: Session, user: User, cid: str) -> Conversation:
    c = db.get(Conversation, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return c


def _owned_docs(db: Session, user: User, ids: list[str]) -> list[Document]:
    if not ids:
        return []
    docs = db.execute(select(Document).where(Document.id.in_(ids), Document.user_id == user.id)).scalars().all()
    if len(docs) != len(set(ids)):
        raise HTTPException(404, "One or more documents were not found")
    return docs


def _set_docs(db: Session, conv: Conversation, docs: list[Document]):
    conv.documents = docs
    db.flush()


def _run_rag(db, user, conv, question, docs) -> RagResult:
    history = [(m.role, m.content) for m in conv.messages[-8:]]
    prev_q = next((m.normalized_query for m in reversed(conv.messages) if m.role == "user" and m.normalized_query), None)
    override = (user.preferences or {}).get("language_override")
    return answer_question(db, user.id, question, docs, history, previous_language=conv.language,
                           language_override=override if override in ("en", "hi", "hinglish") else None, previous_query=prev_q)


def _save_answer(db, conv, res: RagResult) -> Message:
    msg = Message(conversation_id=conv.id, role="assistant", content=res.text, language=res.language,
                  normalized_query=res.normalized_query,
                  meta={**res.meta, "grounded": res.grounded, "needs_clarification": res.needs_clarification,
                        "provider": res.provider, "corrections": res.corrections})
    db.add(msg); db.flush()
    for c in res.citations:
        db.add(Citation(message_id=msg.id, document_id=c.document_id, document_name=c.document_name, chunk_id=c.chunk_id,
                        label=c.label, page_number=c.page_number, passage=c.passage, rects=c.rects, color=c.color,
                        score=c.score, cited_by_model=c.cited_by_model))
    return msg


@router.post("/chat")
def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"chat:{user.id}", get_settings().rate_limit_chat_per_min)
    if body.conversation_id:
        conv = _owned_conversation(db, user, body.conversation_id)
    else:
        conv = Conversation(user_id=user.id, title=body.message.strip()[:60] or "New chat")
        db.add(conv); db.flush()
    if body.document_ids:
        _set_docs(db, conv, _owned_docs(db, user, body.document_ids))
    docs = [d for d in conv.documents if d.status == "indexed"]
    if not docs:
        db.rollback()
        pend = any(d.status in ("processing", "uploading") for d in conv.documents)
        raise HTTPException(400, "Selected documents are still being processed. Please wait until they are indexed." if pend
                            else t("no_documents", "en"))

    res = _run_rag(db, user, conv, body.message, docs)
    umsg = Message(conversation_id=conv.id, role="user", content=body.message, language=res.language,
                   normalized_query=res.normalized_query,
                   meta={"source": body.source, "corrections": res.corrections, "detected_language": res.language})
    db.add(umsg)
    db.flush()
    amsg = _save_answer(db, conv, res)
    conv.language = res.language
    db.commit()
    db.refresh(conv); db.refresh(umsg); db.refresh(amsg)
    return {"conversation": conversation_out(conv), "user_message": message_out(umsg), "assistant_message": message_out(amsg)}


@router.post("/chat/regenerate")
def regenerate(body: RegenerateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"chat:{user.id}", get_settings().rate_limit_chat_per_min)
    old = db.get(Message, body.message_id)
    if not old or old.role != "assistant":
        raise HTTPException(404, "Message not found")
    conv = _owned_conversation(db, user, old.conversation_id)
    msgs = conv.messages
    idx = next(i for i, m in enumerate(msgs) if m.id == old.id)
    if idx == 0 or msgs[idx - 1].role != "user":
        raise HTTPException(400, "No question found for this answer")
    question = msgs[idx - 1].content
    docs = [d for d in conv.documents if d.status == "indexed"]
    if not docs:
        raise HTTPException(400, t("no_documents", "en"))
    saved = list(msgs)
    conv.messages = [m for m in saved if m.id != old.id]  # exclude old answer from history
    res = _run_rag(db, user, conv, question, docs)
    conv.messages = saved
    db.delete(old); db.flush()
    amsg = _save_answer(db, conv, res)
    conv.language = res.language
    db.commit(); db.refresh(amsg)
    return {"assistant_message": message_out(amsg)}


@router.patch("/messages/{message_id}/feedback")
def feedback(message_id: str, body: FeedbackIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.get(Message, message_id)
    if not m:
        raise HTTPException(404, "Message not found")
    _owned_conversation(db, user, m.conversation_id)
    m.feedback = body.value
    db.commit()
    return {"id": m.id, "feedback": m.feedback}


# ----------------------------------------------------------- conversations
@router.get("/conversations")
def list_conversations(q: str | None = Query(default=None, max_length=200), limit: int = Query(50, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Conversation).where(Conversation.user_id == user.id)
    if q:
        like = f"%{q}%"
        ids = select(Message.conversation_id).join(Conversation, Conversation.id == Message.conversation_id).where(
            Conversation.user_id == user.id, Message.content.ilike(like))
        stmt = stmt.where(or_(Conversation.title.ilike(like), Conversation.id.in_(ids)))
    rows = db.execute(stmt.order_by(Conversation.updated_at.desc()).limit(limit)).scalars().all()
    return [conversation_out(c) for c in rows]


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = Conversation(user_id=user.id, title=body.title[:200])
    db.add(c); db.flush()
    _set_docs(db, c, _owned_docs(db, user, body.document_ids))
    db.commit(); db.refresh(c)
    return conversation_out(c)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return conversation_out(_owned_conversation(db, user, conversation_id), with_messages=True)


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: str, body: ConversationUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned_conversation(db, user, conversation_id)
    c.title = body.title
    db.commit()
    return conversation_out(c)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned_conversation(db, user, conversation_id))
    db.commit()
