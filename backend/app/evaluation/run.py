"""Evaluation harness.  Usage:
    python -m app.evaluation.run --dataset app/evaluation/data/sample_dataset.jsonl --pdf-dir <dir with pdfs> [--out report.md]

Uses whatever EMBEDDING_PROVIDER / LLM_PROVIDER / GEMINI_API_KEY you have configured, against an isolated temporary
database and in-memory vector store. Dataset lines (JSONL):
  {"id","pdf","question","language":"en|hi|hinglish","gold_pages":[2],"gold_text":"substring of the evidence",
   "answer_contains":["..."],"tags":["typo","cross_lingual", ...]}
  {"type":"dates","pdf","gold_dates":["2025-03-12"]}
Reported numbers are only as meaningful as the dataset; the bundled sample is a tiny smoke test."""
import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--pdf-dir", required=True)
    ap.add_argument("--out")
    ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args(argv)

    tmp = tempfile.mkdtemp(prefix="indigrag-eval-")
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/eval.db")
    os.environ.setdefault("LOCAL_STORAGE_DIR", f"{tmp}/files")
    os.environ.setdefault("QDRANT_PATH", ":memory:")

    from sqlalchemy import select
    from app.database.session import Base, SessionLocal, engine
    from app.embeddings.providers import get_embedder
    from app.evaluation import metrics as M
    from app.models import Document, ExtractedInsight, User
    from app.multilingual.detect import detect_language
    from app.multilingual.normalize import normalize_query
    from app.rag.llm import get_llm
    from app.rag.pipeline import answer_question
    from app.retrieval.hybrid import retrieve
    from app.services.document_processor import process_document
    from app.services.storage import get_storage

    Base.metadata.create_all(engine)
    db = SessionLocal()
    user = User(email="eval@local", name="eval", password_hash="x")
    db.add(user); db.commit()

    rows = [json.loads(l) for l in open(a.dataset, encoding="utf-8") if l.strip()]
    docs = {}
    for r in rows:
        if r["pdf"] not in docs:
            data = open(os.path.join(a.pdf_dir, r["pdf"]), "rb").read()
            d = Document(user_id=user.id, filename=r["pdf"], size_bytes=len(data), storage_key=f"{user.id}/{r['pdf']}", status="processing")
            db.add(d); db.flush()
            get_storage().put(d.storage_key, data); db.commit()
            process_document(d.id)
            db.refresh(d)
            if d.status != "indexed":
                sys.exit(f"{r['pdf']} failed to index: {d.error}")
            docs[r["pdf"]] = d

    emb, llm = get_embedder(), get_llm()
    per = defaultdict(lambda: defaultdict(list))  # group -> metric -> values
    details = []

    def relevant(hit, r):
        gt = r.get("gold_text")
        if gt:
            return gt.lower() in hit.chunk.text.lower()
        return hit.chunk.page_number in r.get("gold_pages", [])

    for r in (x for x in rows if x.get("type") != "dates"):
        doc = docs[r["pdf"]]
        groups = ["all", r["language"]] + r.get("tags", [])
        det = detect_language(r["question"])
        nq = normalize_query(r["question"], det, set(doc.vocab or []))
        for variant, q in (("raw", r["question"]), ("normalized", nq.normalized)):
            hits = retrieve(db, user.id, [doc], [q], top_k=a.k)
            rel = [relevant(h, r) for h in hits]
            for g in groups:
                per[g][f"{variant}_recall@1"].append(M.recall_at_k(rel, 1))
                per[g][f"{variant}_recall@{a.k}"].append(M.recall_at_k(rel, a.k))
                per[g][f"{variant}_mrr"].append(M.mrr(rel))
                per[g][f"{variant}_ndcg@{a.k}"].append(M.ndcg_at_k(rel, a.k))
        res = answer_question(db, user.id, r["question"], [doc], [], llm=llm)
        ans_ok = all(s.lower() in res.text.lower() for s in r.get("answer_contains", [])) if r.get("answer_contains") else None
        cited_pages = {c.page_number for c in res.citations}
        cit_ok = bool(cited_pages & set(r.get("gold_pages", []))) if r.get("gold_pages") else None
        loc_ok = any(r["gold_text"].lower() in c.passage.lower() and c.rects for c in res.citations) if r.get("gold_text") else None
        lang_ok = res.language == r["language"]
        for g in groups:
            per[g]["language_detected_correctly"].append(float(lang_ok))
            for name, v in (("answer_contains_gold", ans_ok), ("citation_page_correct", cit_ok), ("evidence_localized", loc_ok)):
                if v is not None:
                    per[g][name].append(float(v))
        details.append({"id": r.get("id"), "q": r["question"], "lang": r["language"], "detected": res.language, "normalized": nq.normalized,
                        "answer": res.text[:160], "cited_pages": sorted(cited_pages)})

    date_rows = [x for x in rows if x.get("type") == "dates"]
    dprf = []
    for r in date_rows:
        doc = docs[r["pdf"]]
        found = {i.normalized for i in db.execute(select(ExtractedInsight).where(ExtractedInsight.document_id == doc.id, ExtractedInsight.kind == "date")).scalars() if i.normalized}
        dprf.append(M.prf1(found, set(r["gold_dates"])))

    out = [f"# IndiGRAG evaluation\n", f"embedder: `{emb.name}` (cross-lingual: {emb.cross_lingual}) | llm: `{llm.name}` | questions: {sum(1 for x in rows if x.get('type') != 'dates')}\n"]
    for g in sorted(per, key=lambda x: (x != "all", x)):
        out.append(f"\n## {g}  (n={len(per[g]['language_detected_correctly'])})\n\n| metric | value |\n|---|---|")
        for k, v in per[g].items():
            out.append(f"| {k} | {M.mean(v):.3f} |")
    if dprf:
        out.append("\n## date extraction\n\n| metric | value |\n|---|---|")
        for k in ("precision", "recall", "f1"):
            out.append(f"| {k} | {M.mean(d[k] for d in dprf):.3f} |")
    out.append("\n## per-question details\n")
    for d in details:
        out.append(f"- `{d['id']}` [{d['lang']}→{d['detected']}] {d['q']!r} → normalized {d['normalized']!r}; pages {d['cited_pages']}; answer: {d['answer']!r}")
    text = "\n".join(out)
    print(text)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)


if __name__ == "__main__":
    main()
