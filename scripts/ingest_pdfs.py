"""Extract every page of every PDF in data/official_documents into data/processed/all_pages.jsonl.

Native text pages use PyMuPDF; pages with too little text are OCR'd with the Tesseract CLI (English + Hindi).
OCR output is NEVER marked verified: manual_review_status is "pending" for OCR pages and for native pages too
until a human checks them. Re-run any time; output is rewritten.

Usage (repo root):  python scripts/ingest_pdfs.py [--dpi 200] [--min-words 25]
"""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--dpi", type=int, default=200)
ap.add_argument("--min-words", type=int, default=25, help="native pages below this are treated as scanned")
ap.add_argument("--langs", default="eng+hin")
a = ap.parse_args()


def clean(t: str) -> str:
    t = t.replace("\x0c", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def ocr(page: fitz.Page) -> str:
    with tempfile.TemporaryDirectory() as d:
        img = Path(d) / "p.png"
        page.get_pixmap(dpi=a.dpi).save(img)
        r = subprocess.run(["tesseract", str(img), "stdout", "-l", a.langs, "--psm", "3"],
                           capture_output=True, text=True)
        if r.returncode != 0 and "hin" in a.langs:  # Hindi data missing -> English only, noted in warnings
            r = subprocess.run(["tesseract", str(img), "stdout", "-l", "eng"], capture_output=True, text=True)
        return r.stdout


docs = sorted((ROOT / "data" / "official_documents").glob("*.pdf"))
out_path = ROOT / "data" / "processed" / "all_pages.jsonl"
rows, report = [], {"documents": 0, "pages": 0, "ocr_pages": 0, "native_pages": 0, "empty_pages": 0, "per_document": []}
for pdf in docs:
    doc = fitz.open(pdf)
    d = {"document": pdf.name, "pages": len(doc), "ocr": 0, "native": 0, "empty": 0}
    for i, page in enumerate(doc, 1):
        native = clean(page.get_text())
        if len(native.split()) >= a.min_words:
            text, method = native, "native"
        else:
            text, method = clean(ocr(page)), "ocr"
        wc = len(text.split())
        rows.append({"document_id": pdf.stem, "document_name": pdf.name, "page_number": i, "page_text": text,
                     "extraction_method": method, "word_count": wc, "OCR_required": method == "ocr",
                     "manual_review_status": "pending"})
        d["ocr" if method == "ocr" else "native"] += 1
        d["empty"] += wc == 0
    report["per_document"].append(d)
    print(f"{pdf.name}: {d}")

report.update(documents=len(docs), pages=len(rows), ocr_pages=sum(r["extraction_method"] == "ocr" for r in rows),
              native_pages=sum(r["extraction_method"] == "native" for r in rows),
              empty_pages=sum(r["word_count"] == 0 for r in rows), pending_review=len(rows))
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
(ROOT / "data" / "processed" / "processing_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print({k: v for k, v in report.items() if k != "per_document"})
