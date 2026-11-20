"""Measure retrieval latency on YOUR hardware (no accuracy claims). Usage: python scripts/benchmark_latency.py [--n 200]
Reports cold start and per-method p50/p95 over the seed questions. Run once with and once without dense installed."""
import argparse, json, statistics, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
from indicrag.config import settings
from indicrag.data import load_pages, chunk_pages
from indicrag.nlp import prepare_query, set_vocab, tokenize
from indicrag.retrieval import build_retrievers

ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=200); a = ap.parse_args()
t0 = time.perf_counter()
chunks = chunk_pages(load_pages(settings.data_dir / settings.pages_file), settings.chunk_words, settings.chunk_overlap)
set_vocab({w for c in chunks for w in tokenize(c.chunk_text)})
try:
    R = build_retrievers(chunks, settings.dense_model, settings.index_dir)
except Exception as e:
    print("dense unavailable:", type(e).__name__); R = build_retrievers(chunks, None)
print(f"cold start (load+chunk+index): {time.perf_counter()-t0:.2f}s, {len(chunks)} chunks, methods {sorted(R)}")
f = settings.data_dir / "eval" / "seed_dev.jsonl"
qs = [json.loads(l)["question"] for l in open(f, encoding="utf-8")][: a.n]
for m, r in R.items():
    r.search(prepare_query(qs[0])[0], 5)  # warm-up
    ts = []
    for q in qs:
        t = time.perf_counter(); r.search(prepare_query(q)[0], 5); ts.append((time.perf_counter() - t) * 1000)
    ts.sort(); print(f"{m:8s} p50 {statistics.median(ts):7.2f} ms  p95 {ts[int(.95*len(ts))-1]:7.2f} ms  max {ts[-1]:7.2f} ms")
