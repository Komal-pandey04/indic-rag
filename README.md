# IndicRAG-QA

Evidence-grounded question answering over official university policy PDFs, for English, Hindi (Devanagari) and Romanized Hinglish queries.

> **Status honesty:** the code below runs and its unit tests pass on a tiny synthetic corpus. No accuracy numbers exist yet.
> Real results require your verified QA dataset (`scripts/run_eval.py`). OCR output is **not** manually verified until a reviewer marks pages verified.

## Layout

```
backend/indicrag/   data.py (chunking)  nlp.py (lang-id, normalization)  retrieval.py (TF-IDF, BM25, dense, hybrid RRF, reranker)
                    rag.py (evidence check, answer, citation validation)  evaluation.py (metrics)  speech_text.py  api.py (FastAPI)
backend/tests/      pytest suite
frontend/           Next.js: Home, Chat (voice), Retrieval Lab, Documents
scripts/run_eval.py evaluate all retrievers on a verified QA file
data/               put your PDFs/processed files here (see below)
```

## 1. Data (already included)

The 10 official PDFs are in `data/official_documents/` and have been extracted to `data/processed/all_pages.jsonl`
(70 pages: 68 OCR, 2 native; all marked `pending` manual review, so OCR is **not** verified).
The zip omits the PDFs themselves (size limit): copy your 10 originals into `data/official_documents/` only if you want to re-run
`ingest_pdfs.py` or regenerate review page images (the images are already included in `data/eval/review/pages/`).

**Adding more documents** (the way to make the assistant answer more):
1. Drop new PDFs into `data/official_documents/`.
2. Run `python scripts/ingest_pdfs.py` (needs PyMuPDF + Tesseract with `eng` and `hin`), then restart the backend.
3. Check `GET /gaps` (or `data/logs/unanswered.jsonl`): it lists questions the corpus could not answer, i.e. which documents are missing.

The assistant only answers from documents it has. It cannot be made to answer everything without the official source for it.

## 2. Run

**Docker (easiest)**

```bash
cp .env.example .env
docker compose up --build              # lexical methods + full app
WITH_ML=1 docker compose up --build    # adds dense retrieval (BGE-M3); large download on first run
```

Open http://localhost:3000 (API docs: http://localhost:8000/docs).

**Without Docker** (Python 3.11/3.12 and Node 20)

```bash
./run_local.sh            # your corpus
./run_local.sh sample     # sample corpus
```

Do not use Python 3.14 for the ML stack (no torch/faiss wheels). Keep it in a separate venv.

## 3. Optional LLM answers

Set `ANTHROPIC_API_KEY` in `.env` (backend only, never sent to the browser). Without it the system returns verbatim evidence sentences with citations (retrieval-only mode).

## 4. Tests and evaluation

```bash
cd backend && python -m pytest -q
python scripts/run_eval.py data/eval/dev.jsonl            # original queries
python scripts/run_eval.py data/eval/dev.jsonl --normalized
```

`data/eval/questions_template.jsonl` shows the format. Only rows with `reviewer_status: "verified"` are scored. Keep a separate test file you never tune on.

## Models, datasets and evaluation (added 2026-11-13)

- **Model registry** (`backend/indicrag/models.py`, `GET /models`): bge-m3, Qwen3-Embedding-0.6B, multilingual-e5-large-instruct
  (query instructions applied per model card), MiniLM baseline; bge-reranker-v2-m3 and Qwen3-Reranker-0.6B; Qwen3-4B as a local
  generation candidate. Swap with `INDICRAG_DENSE_MODEL=<key or HF id>`. Check your machine first: `python scripts/hardware_check.py`.
- **Seed QA dataset** (`python scripts/build_seed_dataset.py` -> `data/eval/seed_*.jsonl`): 95 questions x 3 languages = 285 rows from the 10 PDFs,
  every evidence quote machine-checked against its page, dev/test split by question (no leakage). **All rows are `draft`**: a person must
  verify each against the PDF image before it counts. It is a seed, not the finished 300-500 question set.
- **Ablations**: `python scripts/run_ablation.py data/eval/seed_dev.jsonl --split dev --allow-draft --chunk-sizes 100,200,400`;
  add `--dense-models bge-m3,qwen3-embedding-0.6b,multilingual-e5-large-instruct --rerankers bge-reranker-v2-m3,qwen3-reranker-0.6b` on a machine that can download them.
- **Public benchmarks**: `python scripts/run_benchmark.py xquad --download`. See `docs/benchmarks.md` (licenses, status, measured numbers).

### Known limits found by running on the real corpus (preliminary, unverified labels)
- Lexical retrieval cannot cross languages: Hindi queries score hit@1 0.09 on the seed set (0.35 with the hand-made word list). Dense retrieval is required.
- The abstention check counts shared words, so it **refuses 86% of answerable Hindi questions** and still answers some out-of-scope English ones
  (e.g. "Are pets allowed in the hostel?" matched on "hostel"). It needs a language-independent signal (reranker score threshold tuned on dev, or LLM sufficiency check).
- The seed Hinglish questions contain many English keywords, so Hinglish retrieval is probably overstated; real student phrasing must be collected.

## Verifying the QA dataset (the step only people can do)

```bash
python scripts/export_review_sheet.py        # -> data/eval/review/review_sheet.csv + 44 PDF page images
# each reviewer fills: reviewer, base_decision, en_decision, hi_decision, hg_decision (ok / fix / reject) and any fixed_* cells
python scripts/apply_review.py data/eval/review/review_sheet_<name>.csv   # -> verified_dev.jsonl / verified_test.jsonl
python scripts/run_eval.py data/eval/verified_dev.jsonl
```
Compare answers with the PDF image, not the OCR text. A row becomes `verified` only when its answer/page/evidence **and** its own
language wording are accepted by a named reviewer. Have a Hindi speaker check the Hindi rows and someone who writes Hinglish check those.

## Public benchmarks on your machine

```bash
pip install huggingface_hub
python scripts/download_benchmarks.py xquad mlqa miracl indicqa     # licences + SHA-256 recorded in data/benchmarks/MANIFEST.json
```
The development workspace could reach only XQuAD, so MLQA / MIRACL / IndicQA have **not** been run; the downloader prints the exact file
it found and the next command, and reports a failure rather than guessing a layout. IndQA is not included (see `docs/benchmarks.md`).

## What is implemented vs. planned

| Implemented and unit-tested | Implemented, untested on real data | Not yet built |
|---|---|---|
| chunking w/ page metadata, language-id, normalization, TF-IDF, BM25, hybrid RRF, evidence check, citation validation, page-level metrics (Hit/Recall@K, MRR, nDCG@10), model registry, XQuAD run, QA review workflow | dense retrieval (BGE-M3/FAISS), rerankers, LLM generation, MLQA/MIRACL/IndicQA converters (fixtures only), browser TTS/mic components | **verified** QA set, dense/rerank experiments, Evaluation Studio / Analytics / Admin pages, query rewriting, multi-hop, table extraction, policy comparison, citation PDF viewer, chat history, easy/research modes, server TTS/STT, database, auth, paper, slides |

## Notes
- Scores differ in scale per method and are **not** probabilities; compare rankings.
- Abstention uses a term-coverage heuristic (`min_term_coverage`); tune it on the dev set.
- Hinglish voice output has no dedicated voice; the UI says it falls back to the closest one.
