"""Ablation runner: chunk size x query variant x embedding model x reranker, on identical questions and evidence labels.

Usage (repo root), lexical only:
    python scripts/run_ablation.py data/eval/seed_dev.jsonl --allow-draft --chunk-sizes 100,200,400
With models (run on a machine that can download them; ONE model is loaded at a time to bound memory):
    python scripts/run_ablation.py data/eval/dev_verified.jsonl --dense-models bge-m3,qwen3-embedding-0.6b,multilingual-e5-large-instruct \
        --rerankers bge-reranker-v2-m3,qwen3-reranker-0.6b

Rules enforced here:
  * Only reviewer_status == "verified" rows are scored. --allow-draft overrides that for debugging and stamps every
    output "PRELIMINARY - UNVERIFIED LABELS" so it cannot be mistaken for a reportable result.
  * Models that cannot load are recorded as skipped (with the reason), never silently dropped or faked.
  * Use the test split ONCE, with the final configuration chosen on the dev split.
Output: results/ablation_<timestamp>.json and results/ablation_latest.json
"""
import argparse
import gc
import json
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from indicrag.config import settings  # noqa: E402
from indicrag.data import chunk_pages, load_pages  # noqa: E402
from indicrag.evaluation import abstention_metrics, evaluate_retriever, gold_pages  # noqa: E402
from indicrag.nlp import normalize_query, prepare_query  # noqa: E402
from indicrag.rag import answer_question  # noqa: E402
from indicrag.retrieval import BM25Retriever, DenseRetriever, HybridRetriever, RerankedRetriever, TfidfRetriever, make_reranker  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("questions")
ap.add_argument("--split", choices=["dev", "test", "all"], default="all")
ap.add_argument("--allow-draft", action="store_true")
ap.add_argument("--chunk-sizes", default=str(settings.chunk_words))
ap.add_argument("--dense-models", default="")
ap.add_argument("--rerankers", default="")
ap.add_argument("--variants", default="original,normalized,auto")
ap.add_argument("--device", default=None)
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.questions, encoding="utf-8") if l.strip()]
if a.split != "all":
    rows = [r for r in rows if r.get("split") == a.split]
usable = rows if a.allow_draft else [r for r in rows if r.get("reviewer_status") == "verified"]
prelim = a.allow_draft and any(r.get("reviewer_status") != "verified" for r in usable)
print(f"{len(usable)}/{len(rows)} questions used" + ("  *** PRELIMINARY - UNVERIFIED LABELS ***" if prelim else ""))
if not usable:
    sys.exit("No verified questions. Verify the dataset first (reviewer_status: 'verified') or pass --allow-draft for debugging.")
if a.split == "test":
    print("NOTE: test split - report this once, with the configuration frozen on dev.")

VARIANTS = {"original": lambda q: q["question"], "normalized": lambda q: normalize_query(q["question"]),
            "auto": lambda q: prepare_query(q["question"])[0]}
variants = [v for v in a.variants.split(",") if v]


def rss_mb():
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)
    except ImportError:
        return None


def abstention_block(retriever, query_fn):
    """Retrieval-only answer pipeline (no LLM): abstention quality + citation page correctness."""
    abst, cit_ok, cit_n = [], 0, 0
    for q in usable:
        res = retriever.search(query_fn(q), 5)
        ans = answer_question(q["question"], res, use_llm=False)
        gold = q["answerable_status"] == "answerable"
        abst.append({"answerable": gold, "abstained": not ans.answerable})
        if gold and ans.answerable:
            g = gold_pages(q)
            for c in ans.citations:
                cit_n += 1
                cit_ok += (c["document"], c["page"]) in g
    m = abstention_metrics(abst)
    m["answered_answerable"] = sum(1 for r in abst if r["answerable"] and not r["abstained"])
    m["citation_page_correct"] = cit_ok / cit_n if cit_n else None
    return m


pages = load_pages(settings.data_dir / settings.pages_file)
runs, skipped = [], []
dense_keys = [m for m in a.dense_models.split(",") if m]
rerank_keys = [m for m in a.rerankers.split(",") if m]
rerank_cache = {}

for size in [int(x) for x in a.chunk_sizes.split(",")]:
    overlap = max(10, size // 5)
    chunks = chunk_pages(pages, size, overlap)
    tf, bm = TfidfRetriever(chunks), BM25Retriever(chunks)
    configs = [("tfidf", None, tf), ("bm25", None, bm), ("hybrid(tfidf+bm25)", None, HybridRetriever(chunks, [tf, bm]))]
    for dk in dense_keys:  # one dense model in memory at a time
        try:
            t0 = time.perf_counter()
            dn = DenseRetriever(chunks, dk, settings.index_dir, device=a.device)
            build = time.perf_counter() - t0
        except Exception as e:  # missing package, no network, out of memory...
            skipped.append({"model": dk, "chunk_words": size, "reason": f"{type(e).__name__}: {e}"[:300]})
            print(f"SKIPPED dense {dk}: {skipped[-1]['reason']}")
            continue
        hy = HybridRetriever(chunks, [bm, dn])
        configs += [(f"dense[{dk}]", dk, dn), (f"hybrid(bm25+dense)[{dk}]", dk, hy)]
        for rk in rerank_keys:
            try:
                rr = rerank_cache.get(rk) or rerank_cache.setdefault(rk, make_reranker(rk, a.device))
                configs += [(f"hybrid+rerank[{dk}|{rk}]", dk, RerankedRetriever(hy, rr)), (f"dense+rerank[{dk}|{rk}]", dk, RerankedRetriever(dn, rr))]
            except Exception as e:
                skipped.append({"reranker": rk, "chunk_words": size, "reason": f"{type(e).__name__}: {e}"[:300]})
                print(f"SKIPPED reranker {rk}: {skipped[-1]['reason']}")
        extra = {"index_build_seconds": round(build, 3), "embed_seconds": round(getattr(dn, "embed_seconds", 0.0), 3)}
        for name, dkey, r in configs:
            if dkey == dk:
                r.__dict__.setdefault("_extra", extra)
    if rerank_keys and not dense_keys:  # lexical first stage + reranker
        for rk in rerank_keys:
            try:
                rr = rerank_cache.get(rk) or rerank_cache.setdefault(rk, make_reranker(rk, a.device))
                configs.append((f"bm25+rerank[{rk}]", None, RerankedRetriever(bm, rr)))
            except Exception as e:
                skipped.append({"reranker": rk, "reason": f"{type(e).__name__}: {e}"[:300]})
    for v in variants:
        for name, dkey, r in configs:
            runs.append({"chunk_words": size, "overlap": overlap, "n_chunks": len(chunks), "query_variant": v, "method": name,
                         "dense_model": dkey, "metrics": evaluate_retriever(r, usable, query_fn=VARIANTS[v]),
                         "abstention": abstention_block(r, VARIANTS[v]), "peak_rss_mb": rss_mb(), **getattr(r, "_extra", {})})
            o = runs[-1]["metrics"]["overall"]
            print(f"chunk={size:4d} {v:10s} {name:44s} hit@1={o['hit@1']:.3f} hit@5={o['hit@5']:.3f} mrr={o['mrr']:.3f} ndcg@10={o['ndcg@10']:.3f}")
    gc.collect()

out = {"meta": {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "questions_file": a.questions, "split": a.split, "n_questions_used": len(usable),
                "preliminary": prelim, "banner": "PRELIMINARY - UNVERIFIED LABELS; do not report" if prelim else "verified labels only",
                "python": platform.python_version(), "platform": platform.platform(), "dense_models_requested": dense_keys,
                "rerankers_requested": rerank_keys, "granularity": "page-level (chunks deduplicated to pages)"},
       "skipped": skipped, "runs": runs}
Path("results").mkdir(exist_ok=True)
text = json.dumps(out, indent=2, ensure_ascii=False)
Path(f"results/ablation_{time.strftime('%Y%m%d_%H%M%S')}.json").write_text(text, encoding="utf-8")
Path("results/ablation_latest.json").write_text(text, encoding="utf-8")
print(f"wrote results/ablation_latest.json ({len(runs)} runs, {len(skipped)} skipped)")
