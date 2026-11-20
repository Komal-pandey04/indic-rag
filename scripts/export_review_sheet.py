"""Make a review sheet (CSV for Excel/Sheets) + page images so the team can verify the QA dataset against the PDFs.

Usage (repo root):
    python scripts/export_review_sheet.py [--rows data/eval/seed_all.jsonl] [--dpi 110] [--no-images]
Writes data/eval/review/review_sheet.csv and data/eval/review/pages/<doc>_p<N>.png (the exact PDF page to compare).
Give each reviewer a copy; fill the right-hand columns; then run scripts/apply_review.py.
Review rule: compare the expected answer and evidence with the PDF IMAGE, not with the OCR text (OCR is unverified).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from indicrag.review import SHEET_COLUMNS, build_review_rows  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--rows", default=str(ROOT / "data/eval/seed_all.jsonl"))
ap.add_argument("--out", default=str(ROOT / "data/eval/review"))
ap.add_argument("--dpi", type=int, default=110)
ap.add_argument("--no-images", action="store_true")
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.rows, encoding="utf-8") if l.strip()]
sheet = build_review_rows(rows)
out = Path(a.out)
(out / "pages").mkdir(parents=True, exist_ok=True)

if not a.no_images:
    import fitz  # PyMuPDF
    docs_dir = ROOT / "data/official_documents"
    needed = {(r["document"], int(r["page"])) for r in sheet if r["document"]}
    for r in rows:
        for e in r.get("extra_evidence", []):
            needed.add((r["expected_document"], int(e["page"])))
    for doc, page in sorted(needed):
        target = out / "pages" / f"{doc.rsplit('.', 1)[0]}_p{page}.png"
        if target.exists():
            continue
        with fitz.open(docs_dir / doc) as pdf:
            pdf[page - 1].get_pixmap(dpi=a.dpi).save(target)
    print(f"rendered {len(needed)} page images -> {out / 'pages'}")

with open(out / "review_sheet.csv", "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Excel shows Hindi
    w = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
    w.writeheader()
    w.writerows(sheet)
print(f"{len(sheet)} question groups ({len(rows)} rows) -> {out / 'review_sheet.csv'}")
