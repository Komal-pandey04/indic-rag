"""Four retrieval methods (TF-IDF, BM25, multilingual dense, hybrid RRF) + optional cross-encoder reranker."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from .data import Chunk
from .models import ModelSpec, resolve, resolve_device
from .nlp import strip_stopwords, tokenize


@dataclass
class Hit:
    chunk: Chunk
    score: float  # raw method-specific score: NOT a probability and not comparable across methods
    rank: int
    detail: dict | None = None  # e.g. original ranks per first-stage method, fused rank


@dataclass
class Result:
    method: str
    hits: list[Hit]
    latency_ms: float


class Retriever:
    name = "base"
    lexical = False  # lexical members only earn fusion credit when they actually match a query term (score > 0)

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks

    def _scores(self, query: str) -> np.ndarray:
        raise NotImplementedError

    def search(self, query: str, k: int = 5) -> Result:
        t0 = time.perf_counter()
        if not query.strip():
            return Result(self.name, [], 0.0)
        s = self._scores(query)
        order = np.argsort(-s)[:k]
        hits = [Hit(self.chunks[i], float(s[i]), r + 1) for r, i in enumerate(order)]
        return Result(self.name, hits, (time.perf_counter() - t0) * 1000)


class TfidfRetriever(Retriever):
    name = "tfidf"
    lexical = True

    def __init__(self, chunks):
        super().__init__(chunks)
        self.vec = TfidfVectorizer(tokenizer=tokenize, lowercase=False, ngram_range=(1, 2),
                                   sublinear_tf=True, token_pattern=None)
        self.matrix = self.vec.fit_transform([c.chunk_text for c in chunks])

    def _scores(self, query):
        return linear_kernel(self.vec.transform([strip_stopwords(query)]), self.matrix).ravel()


class CharNgramRetriever(Retriever):
    """TF-IDF over character 3-5-grams inside word boundaries: robust to misspellings ('scholarsip', 'attendence'),
    because a typo only breaks a few n-grams instead of the whole word."""
    name = "charngram"
    lexical = True

    def __init__(self, chunks):
        super().__init__(chunks)
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, lowercase=True)
        self.matrix = self.vec.fit_transform([c.chunk_text for c in chunks])

    def _scores(self, query):
        return linear_kernel(self.vec.transform([strip_stopwords(query)]), self.matrix).ravel()


class BM25Retriever(Retriever):
    name = "bm25"
    lexical = True

    def __init__(self, chunks, k1: float = 1.5, b: float = 0.75):
        super().__init__(chunks)
        self.bm25 = BM25Okapi([tokenize(c.chunk_text) for c in chunks], k1=k1, b=b)

    def _scores(self, query):
        return np.asarray(self.bm25.get_scores(tokenize(strip_stopwords(query))))


class DenseRetriever(Retriever):
    """Multilingual dense retrieval for any registry model (bge-m3, qwen3-embedding-0.6b, multilingual-e5-large-instruct,
    the MiniLM baseline, or any HF id). Query/document instruction formats come from the model spec.
    Embeddings are cached on disk keyed by model + prefixes + corpus, so they are never recomputed needlessly."""

    name = "dense"

    def __init__(self, chunks, model: "str | ModelSpec", cache_dir: Path | None = None, use_faiss: bool = True, device: str | None = None):
        super().__init__(chunks)
        from sentence_transformers import SentenceTransformer  # lazy: heavy import

        self.spec = model if isinstance(model, ModelSpec) else resolve(model)
        self.model_name = self.spec.hf_id
        self.device = resolve_device(device or "auto")
        self.model = SentenceTransformer(self.spec.hf_id, device=self.device, **self.spec.st_kwargs)
        self.embed_seconds = 0.0
        emb = self._load_or_embed(cache_dir)
        t0 = time.perf_counter()
        self.index = None
        if use_faiss:
            try:
                import faiss

                self.index = faiss.IndexFlatIP(emb.shape[1])  # inner product on L2-normalized vectors = cosine
                self.index.add(emb)
            except ImportError:
                pass
        self.index_seconds = time.perf_counter() - t0
        self.emb = emb

    def _load_or_embed(self, cache_dir):
        import hashlib

        key = self.spec.hf_id + "|" + self.spec.doc_prefix + "|" + "".join(c.chunk_id + c.chunk_text for c in self.chunks)
        path = (cache_dir / f"emb_{hashlib.md5(key.encode()).hexdigest()}.npy") if cache_dir else None
        if path and path.exists():
            return np.load(path)
        t0 = time.perf_counter()
        emb = self.model.encode([self.spec.format_doc(c.chunk_text) for c in self.chunks], normalize_embeddings=True,
                                batch_size=8, show_progress_bar=False).astype("float32")
        self.embed_seconds = time.perf_counter() - t0
        if path:
            cache_dir.mkdir(parents=True, exist_ok=True)
            np.save(path, emb)
        return emb

    def _scores(self, query):
        q = self.model.encode([self.spec.format_query(query)], normalize_embeddings=True).astype("float32")
        if self.index is not None:
            sims, ids = self.index.search(q, len(self.chunks))
            out = np.full(len(self.chunks), -1.0, dtype="float32")
            out[ids[0]] = sims[0]
            return out
        return (self.emb @ q.T).ravel()


class HybridRetriever(Retriever):
    """Weighted Reciprocal Rank Fusion: score(d) = sum_i w_i / (k + rank_i(d)). Default weights are equal (plain RRF).
    Each hit records its original rank in every member and its fused rank, for the comparison lab."""

    name = "hybrid"

    def __init__(self, chunks, members: list[Retriever], rrf_k: int = 60, pool: int = 20, weights: list[float] | None = None):
        super().__init__(chunks)
        self.members, self.rrf_k, self.pool = members, rrf_k, pool
        self.weights = weights or [1.0] * len(members)
        self._pos = {c.chunk_id: i for i, c in enumerate(chunks)}

    def _fuse(self, query):
        s = np.zeros(len(self.chunks))
        ranks: dict[int, dict] = {}
        for m, w in zip(self.members, self.weights):
            for h in m.search(query, self.pool).hits:
                if m.lexical and h.score <= 0:
                    continue
                i = self._pos[h.chunk.chunk_id]
                s[i] += w / (self.rrf_k + h.rank)
                ranks.setdefault(i, {})[m.name] = h.rank
        return s, ranks

    def _scores(self, query):
        return self._fuse(query)[0]

    def search(self, query: str, k: int = 5) -> Result:
        t0 = time.perf_counter()
        if not query.strip():
            return Result(self.name, [], 0.0)
        s, ranks = self._fuse(query)
        order = [i for i in np.argsort(-s)[:k] if s[i] > 0]
        hits = [Hit(self.chunks[i], float(s[i]), r + 1, {"original_ranks": ranks.get(i, {}), "fused_rank": r + 1})
                for r, i in enumerate(order)]
        return Result(self.name, hits, (time.perf_counter() - t0) * 1000)


# ----------------------------------------------------------------------------------------------- rerankers
QWEN_RERANK_PREFIX = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct '
                      'provided. Note that the answer can only be "yes" or "no".<|im_end|>\n<|im_start|>user\n')
QWEN_RERANK_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def format_qwen_rerank_prompt(query: str, doc: str, instruction: str) -> str:
    """Prompt layout from the Qwen3-Reranker model card."""
    return f"{QWEN_RERANK_PREFIX}<Instruct>: {instruction}\n<Query>: {query}\n<Document>: {doc}{QWEN_RERANK_SUFFIX}"


class _Reranker:
    def score_pairs(self, pairs: list[tuple[str, str]]) -> list[float]:
        raise NotImplementedError

    def rerank(self, query: str, result: Result, k: int = 5) -> Result:
        t0 = time.perf_counter()
        if not result.hits:
            return result
        scores = np.asarray(self.score_pairs([(query, h.chunk.chunk_text) for h in result.hits]))
        order = np.argsort(-scores)[:k]
        hits = [Hit(result.hits[i].chunk, float(scores[i]), r + 1, {"original_rank": result.hits[i].rank}) for r, i in enumerate(order)]
        return Result(result.method + "+rerank", hits, result.latency_ms + (time.perf_counter() - t0) * 1000)


class CrossEncoderReranker(_Reranker):
    """bge-reranker-v2-m3 and other sentence-transformers cross-encoders."""

    def __init__(self, model: "str | ModelSpec", device: str | None = None):
        from sentence_transformers import CrossEncoder

        self.spec = model if isinstance(model, ModelSpec) else resolve(model, "reranker")
        self.model = CrossEncoder(self.spec.hf_id, device=resolve_device(device or "auto"))

    def score_pairs(self, pairs):
        return list(self.model.predict(pairs))


class Qwen3Reranker(_Reranker):
    """Qwen3-Reranker-0.6B: P('yes') from the last-token logits. Written from the model card; NOT executed in the
    development workspace (model downloads were blocked), so treat it as untested until run on your machine."""

    def __init__(self, model: "str | ModelSpec" = "qwen3-reranker-0.6b", device: str | None = None, max_length: int = 2048,
                 instruction: str = "Given a question about university policy, retrieve passages that answer it"):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.spec = model if isinstance(model, ModelSpec) else resolve(model, "reranker")
        self.device, self.max_length, self.instruction, self.torch = resolve_device(device or "auto"), max_length, instruction, torch
        self.tok = AutoTokenizer.from_pretrained(self.spec.hf_id, padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(self.spec.hf_id).to(self.device).eval()
        self.yes, self.no = self.tok.convert_tokens_to_ids("yes"), self.tok.convert_tokens_to_ids("no")

    def score_pairs(self, pairs):
        out = []
        for q, d in pairs:
            enc = self.tok([format_qwen_rerank_prompt(q, d, self.instruction)], return_tensors="pt", truncation=True,
                           max_length=self.max_length).to(self.device)
            with self.torch.no_grad():
                logits = self.model(**enc).logits[:, -1, :]
            two = self.torch.stack([logits[:, self.no], logits[:, self.yes]], dim=1)
            out.append(float(self.torch.softmax(two, dim=1)[0, 1]))
        return out


def make_reranker(name: str, device: str | None = None) -> _Reranker:
    spec = resolve(name, "reranker")
    return Qwen3Reranker(spec, device) if "qwen3-reranker" in spec.hf_id.lower() else CrossEncoderReranker(spec, device)


class RerankedRetriever:
    """first stage (top `pool` candidates) -> cross-encoder -> final top-k. The whole corpus is never reranked."""

    def __init__(self, first_stage: Retriever, reranker: _Reranker, pool: int = 20):
        self.first, self.reranker, self.pool = first_stage, reranker, pool
        self.name = first_stage.name + "+rerank"
        self.chunks = first_stage.chunks

    def search(self, query: str, k: int = 5) -> Result:
        return self.reranker.rerank(query, self.first.search(query, self.pool), min(k, self.pool))


def build_retrievers(chunks, dense_model: str | None = None, cache_dir: Path | None = None, reranker: str | None = None,
                     device: str | None = None, rrf_weights: list[float] | None = None) -> dict:
    r: dict = {"tfidf": TfidfRetriever(chunks), "bm25": BM25Retriever(chunks), "charngram": CharNgramRetriever(chunks)}
    members = [r["bm25"], r["charngram"]]
    if dense_model:
        r["dense"] = DenseRetriever(chunks, dense_model, cache_dir, device=device)
        members.append(r["dense"])
    r["hybrid"] = HybridRetriever(chunks, members, weights=rrf_weights)
    if reranker:
        rk = make_reranker(reranker, device)
        r["hybrid+rerank"] = RerankedRetriever(r["hybrid"], rk)
        if "dense" in r:
            r["dense+rerank"] = RerankedRetriever(r["dense"], rk)
    return r
