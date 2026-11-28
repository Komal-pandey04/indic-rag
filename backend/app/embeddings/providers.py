import hashlib
import logging
import re
import zlib
from abc import ABC, abstractmethod
from functools import lru_cache

import httpx
import numpy as np

from app.core.config import get_settings
from app.multilingual.lexicon import DEVANAGARI_DIGITS

log = logging.getLogger(__name__)
_WORD = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)


class Embedder(ABC):
    name: str
    dim: int
    cross_lingual: bool = False

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> np.ndarray: ...

    @abstractmethod
    def embed_query(self, text: str) -> np.ndarray: ...

    @property
    def collection(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "_", self.name.lower()).strip("_")
        return f"indigrag_{slug}_{self.dim}"


class HashingEmbedder(Embedder):
    """Dependency-free lexical embedder (hashed word + char n-grams). Script-agnostic (works for Devanagari/Latin)
    but NOT cross-lingual. Intended for offline development/tests and as a last-resort fallback."""

    name = "hashing"
    dim = 768

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        words = _WORD.findall(text.lower().translate(DEVANAGARI_DIGITS))
        for w in words:
            feats = [("w", w)]
            padded = f"<{w}>"
            for n in (3, 4):
                feats += [("c", padded[i:i + n]) for i in range(max(1, len(padded) - n + 1))]
            for kind, f in feats:
                h = zlib.crc32(f"{kind}{f}".encode())
                v[h % self.dim] += (1.6 if kind == "w" else 0.6) * (1 if (h >> 20) & 1 else -1)
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_documents(self, texts):
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), dtype=np.float32)

    def embed_query(self, text):
        return self._vec(text)


class SentenceTransformerEmbedder(Embedder):
    cross_lingual = True

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.name = model_name
        self.model = SentenceTransformer(model_name)
        self.dim = int(self.model.get_sentence_embedding_dimension())
        self.e5 = "e5" in model_name.lower()

    def embed_documents(self, texts):
        pre = ["passage: " + t for t in texts] if self.e5 else texts
        return np.asarray(self.model.encode(pre, normalize_embeddings=True, batch_size=16, show_progress_bar=False), dtype=np.float32)

    def embed_query(self, text):
        return np.asarray(self.model.encode(["query: " + text] if self.e5 else [text], normalize_embeddings=True)[0], dtype=np.float32)


class GeminiEmbedder(Embedder):
    """Gemini embedding API: multilingual and cross-lingual, no local model download needed."""

    cross_lingual = True

    def __init__(self, api_key: str, model: str, dim: int):
        self.key, self.model, self.dim = api_key, model, dim
        self.name = f"gemini-{model}"
        self.client = httpx.Client(timeout=60)

    def _batch(self, texts: list[str], task: str) -> np.ndarray:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents"
        out = []
        for i in range(0, len(texts), 50):
            reqs = [{"model": f"models/{self.model}", "content": {"parts": [{"text": t[:8000]}]},
                     "taskType": task, "outputDimensionality": self.dim} for t in texts[i:i + 50]]
            for attempt in range(3):
                r = self.client.post(url, headers={"x-goog-api-key": self.key}, json={"requests": reqs})
                if r.status_code in (429, 500, 502, 503) and attempt < 2:
                    import time; time.sleep(2 ** attempt); continue
                r.raise_for_status(); break
            out += [e["values"] for e in r.json()["embeddings"]]
        arr = np.asarray(out, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True); norms[norms == 0] = 1
        return arr / norms

    def embed_documents(self, texts):
        return self._batch(texts, "RETRIEVAL_DOCUMENT") if texts else np.zeros((0, self.dim), dtype=np.float32)

    def embed_query(self, text):
        return self._batch([text], "RETRIEVAL_QUERY")[0]


@lru_cache(maxsize=4)
def _build(provider: str, st_model: str, gem_key: str, gem_model: str, gem_dim: int) -> Embedder:
    if provider == "hashing":
        return HashingEmbedder()
    if provider == "gemini":
        if not gem_key:
            raise RuntimeError("EMBEDDING_PROVIDER=gemini requires GEMINI_API_KEY")
        return GeminiEmbedder(gem_key, gem_model, gem_dim)
    if provider == "sentence-transformers":
        return SentenceTransformerEmbedder(st_model)
    # auto
    if gem_key:
        return GeminiEmbedder(gem_key, gem_model, gem_dim)
    try:
        import sentence_transformers  # noqa: F401
        return SentenceTransformerEmbedder(st_model)
    except Exception as e:  # not installed / model not downloadable
        log.warning("No multilingual embedder available (%s); using lexical hashing embedder (no cross-lingual retrieval)", e)
        return HashingEmbedder()


def get_embedder() -> Embedder:
    s = get_settings()
    return _build(s.embedding_provider, s.embedding_model, s.gemini_api_key, s.gemini_embedding_model, s.gemini_embedding_dim)
