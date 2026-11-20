"""Download the public benchmarks onto YOUR machine (the development workspace could not reach most hosts).

Usage (repo root):
    python scripts/download_benchmarks.py xquad mlqa miracl indicqa [--out data/benchmarks]
    pip install huggingface_hub      # needed for miracl / indicqa

Every file's SHA-256 and size go into data/benchmarks/MANIFEST.json. Licenses below are as recorded in
docs/benchmarks.md on 2026-11-13; re-check each dataset page before redistributing anything.
These are SUPPLEMENTARY benchmarks. They are never Bennett policy data. data/benchmarks/ is git-ignored.

IndQA is intentionally absent: a public download and licence were not confirmed, and it is graded by an LLM rubric, so it
cannot be scored with the retrieval metrics here. If you obtain the file legitimately, send me its schema.
"""
import argparse
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from indicrag.benchmarks import find_files, safe_extract_zip  # noqa: E402

LICENSE = {"xquad": "CC BY-SA 4.0", "mlqa": "CC-BY-SA-3.0", "miracl": "Apache-2.0", "indicqa": "CC-BY-4.0"}
XQUAD = "https://raw.githubusercontent.com/google-deepmind/xquad/master/xquad.{lang}.json"
MLQA = "https://dl.fbaipublicfiles.com/MLQA/MLQA_V1.zip"

ap = argparse.ArgumentParser()
ap.add_argument("names", nargs="+", choices=sorted(LICENSE))
ap.add_argument("--out", default=str(ROOT / "data/benchmarks"))
a = ap.parse_args()
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
manifest_path = out / "MANIFEST.json"
manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}


def fetch(url: str, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  GET {url}")
    urllib.request.urlretrieve(url, dest)
    return dest


def record(name: str, paths, source: str):
    files = {}
    for p in paths:
        h = hashlib.sha256(Path(p).read_bytes()).hexdigest()
        files[str(Path(p).relative_to(out))] = {"sha256": h, "bytes": Path(p).stat().st_size}
    manifest[name] = {"source": source, "license_as_recorded": LICENSE[name], "downloaded": time.strftime("%Y-%m-%dT%H:%M:%S"), "files": files}


def hf_snapshot(repo: str, patterns: list[str], dest: Path):
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        raise RuntimeError("pip install huggingface_hub  (needed for this benchmark)")
    snapshot_download(repo_id=repo, repo_type="dataset", allow_patterns=patterns, local_dir=dest)
    got = [p for p in dest.rglob("*") if p.is_file() and ".cache" not in p.parts]
    if not got:
        raise RuntimeError(f"No files matched {patterns} in {repo}. Open the dataset page, look at its file list, and adjust the patterns.")
    return got


for name in a.names:
    print(f"\n== {name} ({LICENSE[name]}) ==")
    try:
        if name == "xquad":
            paths = [fetch(XQUAD.format(lang=l), out / "xquad" / f"xquad.{l}.json") for l in ("en", "hi")]
            record(name, paths, XQUAD)
            print("  next: python scripts/run_benchmark.py xquad --query-lang hi --corpus-lang en")
        elif name == "mlqa":
            z = fetch(MLQA, out / "mlqa" / "MLQA_V1.zip")
            paths = safe_extract_zip(z, out / "mlqa")
            record(name, [z], MLQA)
            hi = find_files(out / "mlqa", "test", "context-en-question-hi")
            print("  Hindi-question/English-context file:", hi[0] if hi else "NOT FOUND - inspect the extracted folder")
            if hi:
                print(f"  next: python scripts/run_benchmark.py squad --query-file {hi[0]} --name mlqa")
        elif name == "miracl":
            paths = hf_snapshot("miracl/miracl", ["miracl-v1.0-hi/*"], out / "miracl") + \
                hf_snapshot("miracl/miracl-corpus", ["miracl-corpus-v1.0-hi/*"], out / "miracl-corpus")
            record(name, paths, "hf:miracl/miracl + hf:miracl/miracl-corpus")
            print("  files:", *[str(p.relative_to(out)) for p in paths[:10]], sep="\n    ")
            print("  next: use run_benchmark.py miracl --topics <dev topics.tsv> --qrels <dev qrels.tsv> --corpus <corpus.jsonl>"
                  "\n        (compressed .gz files must be gunzipped first; the corpus is subsampled, so do not compare with the leaderboard)")
        elif name == "indicqa":
            paths = hf_snapshot("ai4bharat/IndicQA", ["*hi*", "*.md", "*.json*"], out / "indicqa")
            record(name, paths, "hf:ai4bharat/IndicQA")
            print("  files:", *[str(p.relative_to(out)) for p in paths[:10]], sep="\n    ")
            print("  The schema was not verified. If these are SQuAD-format JSON, run: "
                  "python scripts/run_benchmark.py squad --query-file <file> --name indicqa")
    except Exception as e:  # network blocked, host moved, schema surprise: report, never fake
        print(f"  FAILED: {type(e).__name__}: {e}")
        manifest.setdefault("failed", {})[name] = str(e)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
print(f"\nmanifest: {manifest_path}")
