from app.models import Citation, Conversation, Message


def citation_out(c: Citation) -> dict:
    return {"id": c.id, "label": c.label, "document_id": c.document_id, "document_name": c.document_name, "chunk_id": c.chunk_id,
            "page_number": c.page_number, "passage": c.passage, "rects": c.rects, "color": c.color, "score": c.score,
            "cited_by_model": c.cited_by_model}


def message_out(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "language": m.language, "normalized_query": m.normalized_query,
            "meta": m.meta, "feedback": m.feedback, "created_at": m.created_at.isoformat(),
            "citations": [citation_out(c) for c in m.citations]}


def conversation_out(c: Conversation, with_messages: bool = False) -> dict:
    d = {"id": c.id, "title": c.title, "language": c.language, "created_at": c.created_at.isoformat(),
         "updated_at": c.updated_at.isoformat(),
         "documents": [{"id": x.id, "filename": x.filename} for x in c.documents]}
    if with_messages:
        d["messages"] = [message_out(m) for m in c.messages]
    return d
