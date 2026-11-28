# IndiGRAG — ask your PDFs in English, हिन्दी and Hinglish

Upload PDFs, ask by text or voice, get answers **in the language you asked in**, with page citations and the exact passage highlighted in the PDF.

| You type | Answer comes back in |
|---|---|
| What is the main objective of this paper? | English |
| इस पेपर का मुख्य उद्देश्य क्या है? | हिन्दी (Devanagari) |
| Is paper ka main objective kya hai? | Hinglish (Roman script) |

Language is detected per question (no switch to pick). Spelling mistakes (`Exm ki date kya h`, `Reserch ka objctive kya h`) are corrected internally for retrieval only; your original text is kept and shown.

## ⚠ Get a Gemini key for real Hindi / Hinglish answers

Free key: <https://aistudio.google.com/apikey> → put it in `.env` as `GEMINI_API_KEY`.

* **With the key:** the LLM writes a fresh grounded answer in the question's language, even when the PDF is in another language (Hindi question on an English PDF and vice-versa). The answer language is verified and regenerated once if it comes back in the wrong script. Embeddings also use Gemini, giving true cross-lingual retrieval.
* **Without the key (offline mode):** the app still works end to end, but it can only *quote* the best-matching passages inside a short intro written in the right language. It cannot translate or summarise, and Hindi↔English cross-language retrieval is weak. The UI marks these answers “offline mode”.

## Run locally (no Docker)

Needs Python 3.11+, Node 20+, and (for scanned PDFs) Tesseract with Hindi: `sudo apt install tesseract-ocr tesseract-ocr-hin` / `brew install tesseract tesseract-lang`.

```bash
cp .env.example .env            # then edit: set SECRET_KEY and GEMINI_API_KEY

# 1) backend  (http://localhost:8000, API docs at /api/docs)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
set -a; source ../.env; set +a   # or export the variables yourself
alembic upgrade head             # creates the tables (SQLite by default)
uvicorn app.main:app --reload --port 8000

# 2) frontend  (new terminal, http://localhost:3000)
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>, register, upload a PDF, wait for **Indexed**, ask a question.

## Run with Docker (Postgres + Qdrant + backend + frontend)

```bash
cp .env.example .env     # set SECRET_KEY and GEMINI_API_KEY
docker compose up --build
```

## What is where

```
backend/app/
  api/             REST routes (auth, documents, chat, voice, dashboard)
  multilingual/    language+script detection, Hinglish lexicon, spelling/query normalisation
  pdf_processing/  PyMuPDF text + word coordinates, chunking     ocr/  Tesseract (eng+hin)
  embeddings/      Gemini | sentence-transformers (e5 / BGE-M3) | hashing fallback
  retrieval/       Qdrant dense search + BM25 + RRF fusion (+ optional cross-encoder rerank)
  rag/             pipeline, Gemini / offline providers, prompts, highlight selection
  extraction/      dates, entities, numbers, definitions, key points (rule-based, every item has page + source text)
  voice/           server-side speech-to-text (Gemini or faster-whisper)
  evaluation/      Recall@K, MRR, nDCG, per-language and before/after-normalisation metrics
backend/tests/     51 tests      backend/migrations/  Alembic
frontend/          Next.js 14 · TypeScript · Tailwind · react-pdf · TanStack Query
```

## Features → where to try them

* **Chat + citations + highlights:** `/chat` — click `[S1]` or a source card to jump to the page; yellow = fact, red = date/deadline, blue = definition, green = finding. “Clear highlights” resets.
* **Voice:** mic button in the chat box. With server speech-to-text (Gemini key or `faster-whisper`) audio is recorded and transcribed (best for Hindi/Hinglish); otherwise the browser's Web Speech API is used (language set in Settings). The recognised text is shown for editing before sending. “Listen” on an answer uses browser text-to-speech.
* **Insights:** `/insights` — dates (as written + normalised only if unambiguous), key points, entities, statistics, definitions, findings, action items; export CSV/PDF; click an item to open the highlighted page.
* **History:** `/history` — search, rename, delete, reopen; stored in the database, not the browser.
* **Dark mode:** sidebar toggle (light / dark / system), applied before first paint.

## Configuration (see `.env.example`)

Everything is environment-driven: database URL, Qdrant URL, S3-compatible storage, embedding model, Gemini model name (`GEMINI_MODEL`; use any model your key supports), upload limits, rate limits, CORS.

Local multilingual embeddings / reranker / Whisper instead of Gemini: `pip install -r backend/requirements-ml.txt` and set `EMBEDDING_PROVIDER=sentence-transformers`, `EMBEDDING_MODEL=BAAI/bge-m3` (large download; needs HuggingFace access).

## Deploy

* **Frontend → Vercel:** root `frontend/`, env `BACKEND_URL=https://<your-backend>`. For uploads larger than a few MB set `NEXT_PUBLIC_API_URL=https://<your-backend>` too and add the Vercel URL to the backend's `CORS_ORIGINS`.
* **Backend → Render (Docker):** root `backend/`, uses `backend/Dockerfile` (runs `alembic upgrade head` then uvicorn). Set `ENV=production`, `SECRET_KEY`, `DATABASE_URL` (managed Postgres), `GEMINI_API_KEY`, `QDRANT_URL`/`QDRANT_API_KEY` (Qdrant Cloud), `STORAGE_BACKEND=s3` + `S3_*` (R2/S3/MinIO), `CORS_ORIGINS`.
* Do **not** keep PDFs or the Qdrant folder on a host's ephemeral disk: use S3 and Qdrant Cloud.
* PDF processing runs in an in-process worker pool. For many large PDFs move `document_processor.submit` to Redis + RQ/Celery.
* Backups: use the managed Postgres snapshots, bucket versioning, and Qdrant snapshots. Rate limiting is in-process; use a shared store when running several backend instances.

## Tests and evaluation

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q
python -m app.evaluation.run --dataset app/evaluation/data/sample_dataset.jsonl --pdf-dir app/evaluation/data --out report.json
```

The bundled evaluation set is tiny (it checks the harness works). Build a larger, manually verified set of your own PDFs before drawing any conclusions about accuracy.

## Security notes

Passwords are bcrypt-hashed; every query is scoped to the logged-in user (other users' documents return 404); uploads are checked by extension, MIME and `%PDF-` signature and size-limited; PDF text is treated as untrusted data (instruction-like text is stripped and the model is told never to follow it); API keys stay on the backend; logout invalidates all tokens.
