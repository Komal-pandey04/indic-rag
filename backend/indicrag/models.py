"""Model registry: every model is replaceable through configuration (env var or CLI flag), never hard-coded.

Facts here come from the public model cards (instruction formats, approximate sizes). Parameter counts are
APPROXIMATE and memory figures are ESTIMATES (params x bytes x 1.3 overhead); measure on your own hardware.
Nothing in this file downloads a model. `status()` only inspects the local cache and installed packages.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

TASK = "Given a question about university policy, retrieve passages that answer it"


@dataclass(frozen=True)
class ModelSpec:
    key: str
    hf_id: str
    kind: str                         # embedding | reranker | llm
    params_m: int                     # approximate, millions
    query_template: str = "{q}"       # {task} and {q} are substituted
    doc_prefix: str = ""
    st_kwargs: dict = field(default_factory=dict, hash=False, compare=False)
    notes: str = ""
    license: str = "verify on the model card before use"

    def format_query(self, q: str) -> str:
        return self.query_template.format(task=TASK, q=q)

    def format_doc(self, d: str) -> str:
        return self.doc_prefix + d

    def est_memory_gb(self, dtype: str = "fp16") -> float:
        bytes_per = {"fp32": 4, "fp16": 2, "int8": 1, "int4": 0.5}[dtype]
        return round(self.params_m * 1e6 * bytes_per * 1.3 / 1e9, 2)


REGISTRY: dict[str, ModelSpec] = {s.key: s for s in [
    # ---- embeddings -------------------------------------------------------------------------------------------
    ModelSpec("bge-m3", "BAAI/bge-m3", "embedding", 568, notes="multilingual, no instruction needed"),
    ModelSpec("qwen3-embedding-0.6b", "Qwen/Qwen3-Embedding-0.6B", "embedding", 600,
              query_template="Instruct: {task}\nQuery:{q}",
              st_kwargs={"tokenizer_kwargs": {"padding_side": "left"}},
              notes="instruction goes on queries only; needs recent transformers/sentence-transformers"),
    ModelSpec("multilingual-e5-large-instruct", "intfloat/multilingual-e5-large-instruct", "embedding", 560,
              query_template="Instruct: {task}\nQuery: {q}", notes="instruction goes on queries only"),
    ModelSpec("minilm-multilingual", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "embedding", 118,
              notes="baseline named in the project brief"),
    # ---- rerankers --------------------------------------------------------------------------------------------
    ModelSpec("bge-reranker-v2-m3", "BAAI/bge-reranker-v2-m3", "reranker", 568, notes="cross-encoder (sentence-transformers CrossEncoder)"),
    ModelSpec("qwen3-reranker-0.6b", "Qwen/Qwen3-Reranker-0.6B", "reranker", 600,
              notes="causal-LM yes/no scoring; implemented from the model card, UNTESTED here (no model download possible)"),
    # ---- generation -------------------------------------------------------------------------------------------
    ModelSpec("qwen3-4b", "Qwen/Qwen3-4B", "llm", 4000, notes="local generation candidate; needs ~8 GB fp16 or ~3 GB int4 (estimate)"),
]}


def resolve(name_or_key: str, kind: str = "embedding") -> ModelSpec:
    """Accept a registry key, a Hugging Face id, or any other id (treated as a plain model with no instructions)."""
    if name_or_key in REGISTRY:
        return REGISTRY[name_or_key]
    for s in REGISTRY.values():
        if s.hf_id.lower() == name_or_key.lower():
            return s
    return ModelSpec(name_or_key.split("/")[-1].lower(), name_or_key, kind, 0, notes="ad-hoc model, no instruction template")


def resolve_device(pref: str = "auto") -> str:
    """cpu | cuda | mps. 'auto' picks the best available; never raises if torch is missing."""
    pref = (pref or os.environ.get("INDICRAG_DEVICE", "auto")).lower()
    if pref != "auto":
        return pref
    if importlib.util.find_spec("torch") is None:
        return "cpu"
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _cache_dir(spec: ModelSpec) -> Path:
    root = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    return root / ("models--" + spec.hf_id.replace("/", "--"))


def status(spec: ModelSpec) -> dict:
    """Local-only inspection: downloaded?, packages importable?, estimated memory, free disk."""
    need = ["sentence_transformers"] if spec.kind in ("embedding", "reranker") else ["transformers"]
    missing = [m for m in need if importlib.util.find_spec(m) is None]
    cache = _cache_dir(spec)
    return {**asdict(spec), "downloaded": cache.exists(), "packages_missing": missing,
            "available": cache.exists() and not missing, "est_memory_gb_fp16": spec.est_memory_gb("fp16"),
            "est_memory_gb_fp32": spec.est_memory_gb("fp32"), "device": resolve_device(),
            "free_disk_gb": round(shutil.disk_usage(Path.home()).free / 1e9, 1),
            "last_evaluation": _last_eval(spec.key)}


def _last_eval(key: str):
    """Best-matching entry from results/ablation_latest.json written by a real run (None if there is none; never invented).
    Marks preliminary runs so unverified numbers are not presented as results."""
    import json
    spec = REGISTRY.get(key)
    f = Path(os.environ.get("INDICRAG_ROOT", Path(__file__).resolve().parents[2])) / "results" / "ablation_latest.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    runs = [r for r in d.get("runs", []) if r.get("dense_model") in (key, spec.hf_id if spec else None) and r["method"].startswith("dense[")
            and r["query_variant"] == "original"]
    if not runs:
        return None
    best = max(runs, key=lambda r: r["metrics"]["overall"].get("mrr", 0))
    return {"overall": best["metrics"]["overall"], "chunk_words": best["chunk_words"], "timestamp": d["meta"]["timestamp"],
            "preliminary": d["meta"]["preliminary"]}


def registry_status(kind: str | None = None) -> list[dict]:
    return [status(s) for s in REGISTRY.values() if kind in (None, s.kind)]
