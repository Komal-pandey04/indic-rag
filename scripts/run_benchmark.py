"""Supplementary public-benchmark retrieval check (NOT Bennett data; never report it as Bennett results).

XQuAD is fully parallel across languages, so Hindi questions against ENGLISH passages mirrors the project's
cross-lingual setting (Hindi query -> English document). Questions are scored page(paragraph)-level.

Usage (repo root):
    python scripts/run_benchmark.py xquad --download                       # fetches en/hi JSON (CC BY-SA 4.0)
    python scripts/run_benchmark.py xquad --query-lang hi --corpus-lang en [--dense-models bge-m3,...] [--limit 400]
    python scripts/run_benchmark.py squad --query-file MLQA_V1/test/test-context-en-question-hi.json --name mlqa   # MLQA / Indic-QA (SQuAD format)
    python scripts/run_benchmark.py miracl --topics T.tsv --qrels Q.tsv --corpus C.jsonl [--max-negatives 20000]
Output: results/benchmark_<name>.json
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from indicrag.benchmarks import miracl_retrieval, squad_retrieval  # noqa: E402
from indicrag.config import settings  # noqa: E402
from indicrag.evaluation import evaluate_retriever  # noqa: E402
from indicrag.retrieval import BM25Retriever, DenseRetriever, HybridRetriever, TfidfRetriever  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("benchmark", choices=["xquad", "miracl", "squad"])
ap.add_argument("--download", action="store_true")
ap.add_argument("--query-lang", default="hi")
ap.add_argument("--corpus-lang", default="en")
ap.add_argument("--dense-models", default="")
ap.add_argument("--limit", type=int, default=0, help="evaluate only the first N questions (0 = all)")
ap.add_argument("--query-file", help="squad mode: SQuAD-format JSON whose questions are evaluated")
ap.add_argument("--corpus-file", help="squad mode: SQuAD-format JSON whose paragraphs are the corpus (default: same file; use for MLQA context-en-question-hi.json, Indic-QA)")
ap.add_argument("--name", default="squad")
ap.add_argument("--topics"); ap.add_argument("--qrels"); ap.add_argument("--corpus")
ap.add_argument("--max-negatives", type=int, default=20000)
a = ap.parse_args()

if a.benchmark == "xquad":
    d = ROOT / "data" / "benchmarks" / "xquad"
    d.mkdir(parents=True, exist_ok=True)
    if a.download:
        for lang in {a.query_lang, a.corpus_lang}:
            url = f"https://raw.githubusercontent.com/google-deepmind/xquad/master/xquad.{lang}.json"
            urllib.request.urlretrieve(url, d / f"xquad.{lang}.json")
            print("downloaded", url)
    chunks, questions = squad_retrieval(d / f"xquad.{a.query_lang}.json", d / f"xquad.{a.corpus_lang}.json", "xquad")
    name = f"xquad_{a.query_lang}_to_{a.corpus_lang}"
elif a.benchmark == "squad":
    qf = Path(a.query_file)
    chunks, questions = squad_retrieval(qf, Path(a.corpus_file or a.query_file), a.name)
    name = f"{a.name}_{qf.stem}"
else:
    chunks, questions = miracl_retrieval(Path(a.topics), Path(a.qrels), Path(a.corpus), a.max_negatives)
    name = "miracl_subsampled"
if a.limit:
    questions = questions[: a.limit]

tf, bm = TfidfRetriever(chunks), BM25Retriever(chunks)
rets = {"tfidf": tf, "bm25": bm, "hybrid(tfidf+bm25)": HybridRetriever(chunks, [tf, bm])}
skipped = []
for dk in [m for m in a.dense_models.split(",") if m]:
    try:
        t0 = time.perf_counter()
        dn = DenseRetriever(chunks, dk, settings.index_dir)
        rets[f"dense[{dk}]"] = dn
        rets[f"hybrid(bm25+dense)[{dk}]"] = HybridRetriever(chunks, [bm, dn])
        print(f"{dk}: index built in {time.perf_counter() - t0:.1f}s")
    except Exception as e:
        skipped.append({"model": dk, "reason": f"{type(e).__name__}: {e}"[:300]})
        print("SKIPPED", dk, skipped[-1]["reason"])

res = {}
for m, r in rets.items():
    res[m] = evaluate_retriever(r, questions)["overall"]
    o = res[m]
    print(f"{name:20s} {m:42s} hit@1={o['hit@1']:.3f} hit@5={o['hit@5']:.3f} mrr={o['mrr']:.3f} ndcg@10={o['ndcg@10']:.3f}  n={o['n']} corpus={len(chunks)}")
Path("results").mkdir(exist_ok=True)
Path(f"results/benchmark_{name}.json").write_text(json.dumps(
    {"benchmark": a.benchmark, "task": name, "note": "supplementary public benchmark; NOT Bennett policy data", "n_questions": len(questions),
     "n_passages": len(chunks), "skipped": skipped, "results": res}, indent=2, ensure_ascii=False), encoding="utf-8")
