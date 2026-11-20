"""Evaluate all retrievers on a verified QA file and write results/metrics.json.

Usage (from repo root):  python scripts/run_eval.py data/eval/dev.jsonl [--normalized]
Only rows with reviewer_status == "verified" are used, so unreviewed drafts can't inflate results.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from indicrag.config import settings
from indicrag.data import chunk_pages, load_pages
from indicrag.evaluation import evaluate_retriever
from indicrag.nlp import normalize_query
from indicrag.retrieval import build_retrievers

ap = argparse.ArgumentParser()
ap.add_argument("questions")
ap.add_argument("--normalized", action="store_true", help="use normalized query variant")
ap.add_argument("--dense-model", default=settings.dense_model)
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.questions, encoding="utf-8") if l.strip()]
verified = [r for r in rows if r.get("reviewer_status") == "verified"]
print(f"{len(verified)}/{len(rows)} questions verified; evaluating on verified only")
if not verified:
    sys.exit("No verified questions. Review the dataset first (set reviewer_status to 'verified').")

pages = load_pages(settings.data_dir / settings.pages_file)
chunks = chunk_pages(pages, settings.chunk_words, settings.chunk_overlap)
try:
    rets = build_retrievers(chunks, a.dense_model, settings.index_dir)
except Exception as e:
    print(f"Dense unavailable ({e}); lexical only")
    rets = build_retrievers(chunks, None)

fn = (lambda q: normalize_query(q["question"])) if a.normalized else (lambda q: q["question"])
out = {"config": {"chunk_words": settings.chunk_words, "overlap": settings.chunk_overlap,
                  "dense_model": a.dense_model if "dense" in rets else None, "normalized": a.normalized,
                  "n_questions": len(verified), "n_chunks": len(chunks)},
       "results": {m: evaluate_retriever(r, verified, query_fn=fn) for m, r in rets.items()}}
Path("results").mkdir(exist_ok=True)
Path("results/metrics.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
for m, r in out["results"].items():
    o = r["overall"]
    print(f"{m:7s} hit@1={o['hit@1']:.3f} hit@3={o['hit@3']:.3f} hit@5={o['hit@5']:.3f} mrr={o['mrr']:.3f}")
