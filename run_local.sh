#!/usr/bin/env bash
# Local (non-Docker) run. Usage: ./run_local.sh [sample]
#   ./run_local.sh          -> uses ./data/processed/all_pages.jsonl (your real corpus)
#   ./run_local.sh sample   -> uses the tiny SAMPLE corpus to check the setup
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
if [ "$1" = "sample" ]; then export INDICRAG_DATA="$PWD/data" INDICRAG_PAGES="sample/all_pages.jsonl"; fi
(cd backend && uvicorn indicrag.api:app --host 0.0.0.0 --port 8000) &
BACK=$!
trap "kill $BACK" EXIT
cd frontend && npm install && npm run dev
