"""Apply filled review sheet(s) to the QA dataset. Only explicit decisions from a named reviewer change a row.

Usage (repo root):
    python scripts/apply_review.py data/eval/review/review_sheet_alice.csv [more sheets...] [--rows data/eval/seed_all.jsonl]
Writes data/eval/reviewed_all.jsonl, verified_dev.jsonl and verified_test.jsonl (verified rows only).
Columns to fill: reviewer, base_decision (ok/fix/reject) for the answer+page+evidence, and en/hi/hg_decision for the wording.
A row is verified only when its base AND its own language wording are both ok/fix. Blank = still draft.
If two sheets decide the same question, the later file wins; the reviewer name is kept on each row.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from indicrag.review import apply_decisions  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("sheets", nargs="+")
ap.add_argument("--rows", default=str(ROOT / "data/eval/seed_all.jsonl"))
ap.add_argument("--out-dir", default=str(ROOT / "data/eval"))
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.rows, encoding="utf-8") if l.strip()]
decisions = {}
for s in a.sheets:
    with open(s, newline="", encoding="utf-8-sig") as f:
        for d in csv.DictReader(f):
            if any((d.get(k) or "").strip() for k in ("base_decision", "en_decision", "hi_decision", "hg_decision")):
                decisions[d["base_id"]] = d
try:
    new_rows, summary = apply_decisions(rows, list(decisions.values()))
except ValueError as e:
    sys.exit("Review sheet has problems, nothing written:\n  " + str(e).replace("; ", "\n  "))

out = Path(a.out_dir)
def dump(path, rs):
    with open(path, "w", encoding="utf-8") as f:
        for r in rs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
dump(out / "reviewed_all.jsonl", new_rows)
ver = [r for r in new_rows if r["reviewer_status"] == "verified"]
dump(out / "verified_dev.jsonl", [r for r in ver if r["split"] == "dev"])
dump(out / "verified_test.jsonl", [r for r in ver if r["split"] == "test"])
print(summary, "| verified dev:", sum(r["split"] == "dev" for r in ver), "test:", sum(r["split"] == "test" for r in ver))
