# External benchmarks: what they are for and what is verified

These are **supplementary** checks of multilingual retrieval/QA ability. They are not Bennett policy data and must
never be presented as such. The primary dataset is the Bennett corpus plus your own verified QA set
(`data/eval/`). Facts below were read from the dataset pages on 2026-11-13; re-check licenses before redistributing.

| Benchmark | License (as stated on its page) | Hindi | What it measures | How this repo uses it | Status |
|---|---|---|---|---|---|
| **XQuAD** | CC BY-SA 4.0 | yes (`xquad.hi.json`) | extractive reading comprehension, 240 paragraphs / 1,190 QA pairs, fully parallel across 11 languages | Converted to retrieval: question -> its paragraph. **Hindi question against English paragraphs** mirrors the Bennett setting. `scripts/run_benchmark.py xquad` | **Implemented and run** (lexical methods; see below) |
| **MLQA** | CC-BY-SA-3.0 (HF card) | yes (card lists a Hindi test split of 4,918) | cross-lingual extractive QA | `squad_retrieval()` accepts SQuAD-format files. The HF repo is script-based; get the SQuAD-format JSON from the MLQA GitHub release | Converter tested on XQuAD only; **not run on MLQA** |
| **MIRACL** | Apache-2.0 | yes (train 1,169 / dev 350 queries) | monolingual passage retrieval with TREC qrels; corpus is a separate dataset `miracl/miracl-corpus` | `miracl_retrieval()` + `run_benchmark.py miracl`; corpus is **subsampled**, so numbers are not comparable with the official leaderboard | Converter tested on a synthetic fixture; **not run on real MIRACL** |
| **IndicQA** (AI4Bharat) | CC-BY-4.0 | yes | context-grounded extractive QA across Indian languages | SQuAD-style files can go through `squad_retrieval()`; the card does not state per-language counts or config names | **Not run**; schema unverified |
| **IndQA** (OpenAI) | not stated on the announcement page | yes, plus Hinglish | 2,278 expert questions, 12 languages, 10 cultural domains; **rubric graded by a model**, open-ended answers | **Not integrated.** A public download and license were not confirmed, and it is an answer-quality benchmark, not a retrieval benchmark, so it does not fit the retrieval metrics | Not integrated |

## Getting the data
`python scripts/download_benchmarks.py xquad mlqa miracl indicqa` (run on a machine with normal internet access). Status as of 2026-11-15:
XQuAD downloads and runs; MLQA / MIRACL / IndicQA downloads were refused by the development workspace's network, so their
converters have only been tested on small fixtures and the downloader does not assume a file layout; it lists what it found.
IndQA: not integrated (no confirmed public download or licence; answers are rubric-graded by a model, not retrieval-scored).

## Measured here (lexical only, XQuAD, page = paragraph, 1,190 questions, 240 passages)

Real run on 2026-11-13 with `scripts/run_benchmark.py`. Dense models could not be downloaded in the development
workspace, so no dense number exists yet.

| Query -> corpus | Method | Hit@1 | Hit@5 | MRR | nDCG@10 |
|---|---|---:|---:|---:|---:|
| en -> en | BM25 | 0.921 | 0.985 | 0.951 | 0.960 |
| hi -> hi | BM25 | 0.904 | 0.969 | 0.934 | 0.945 |
| **hi -> en** | BM25 | **0.107** | 0.183 | 0.139 | 0.153 |
| **hi -> en** | TF-IDF | 0.104 | 0.182 | 0.138 | 0.152 |

Reading: word-matching works when query and passages share a language and collapses across languages. That is the
gap multilingual dense retrieval is meant to close; whether bge-m3 / Qwen3-Embedding / multilingual-e5 close it is
what `run_benchmark.py xquad --dense-models ...` will show on your machine.

## Not applicable to the Bennett task
XQuAD/MLQA/IndicQA test reading comprehension of a given context, MIRACL tests Hindi-to-Hindi retrieval. None test
Hinglish, policy documents or abstention. Use them to sanity-check that an embedding model handles Hindi at all, then
decide on the Bennett verified set.
