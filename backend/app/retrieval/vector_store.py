import threading
import uuid

import numpy as np
from qdrant_client import QdrantClient, models

from app.core.config import get_settings


_client: QdrantClient | None = None
_lock = threading.RLock()  # embedded Qdrant allows one client per folder; documents are processed in parallel threads


def get_client() -> QdrantClient:
    """Process-wide singleton, safe to call from several threads at once."""
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                s = get_settings()
                if s.qdrant_url:
                    _client = QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key or None)
                elif s.qdrant_path == ":memory:":
                    _client = QdrantClient(":memory:")
                else:
                    _client = QdrantClient(path=s.qdrant_path)
    return _client


def ensure_collection(name: str, dim: int):
    c = get_client()
    with _lock:
        if not c.collection_exists(name):
            c.create_collection(name, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))
            for f in ("user_id", "document_id"):
                try:
                    c.create_payload_index(name, f, models.PayloadSchemaType.KEYWORD)
                except Exception:
                    pass


def upsert(name: str, dim: int, chunk_ids: list[str], vectors: np.ndarray, payloads: list[dict]):
    ensure_collection(name, dim)
    c = get_client()
    for i in range(0, len(chunk_ids), 128):
        c.upsert(name, points=[
            models.PointStruct(id=str(uuid.UUID(cid)), vector=vectors[j].tolist(), payload={**payloads[j], "chunk_id": cid})
            for j, cid in zip(range(i, min(i + 128, len(chunk_ids))), chunk_ids[i:i + 128])
        ])


def search(name: str, vector: np.ndarray, user_id: str, document_ids: list[str], limit: int) -> list[tuple[str, float]]:
    c = get_client()
    if not c.collection_exists(name):
        return []
    flt = models.Filter(must=[
        models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id)),
        models.FieldCondition(key="document_id", match=models.MatchAny(any=document_ids)),
    ])
    res = c.query_points(name, query=vector.tolist(), query_filter=flt, limit=limit, with_payload=True)
    return [(p.payload["chunk_id"], float(p.score)) for p in res.points]


def delete_document(name: str | None, document_id: str):
    if not name:
        return
    c = get_client()
    if c.collection_exists(name):
        c.delete(name, points_selector=models.FilterSelector(filter=models.Filter(must=[
            models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))])))
