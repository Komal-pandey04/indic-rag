"""Converters that turn external public benchmarks into the same retrieval format used for the Bennett corpus.

These are SUPPLEMENTARY sanity checks of multilingual retrieval ability. They are never Bennett policy data and must
not be reported as such. Each benchmark has its own license (see docs/benchmarks.md); check it before redistributing.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .data import Chunk


def _chunk(doc: str, page: int, text: str) -> Chunk:
    return Chunk(f"{doc}::p{page}", doc, doc, page, text, len(text.split()), f"{doc}, p.{page}")


def squad_retrieval(query_file: Path, corpus_file: Path, name: str = "squad"):
    """SQuAD-format files (XQuAD, MLQA GitHub files, SQuAD-style IndicQA) -> (chunks, questions).

    One 'page' per paragraph. Queries come from `query_file`; the corpus comes from `corpus_file`. For a fully parallel
    benchmark such as XQuAD, passing the Hindi file as queries and the English file as corpus gives a Hindi-question ->
    English-passage task that mirrors the Bennett setting. Paragraphs are aligned by (article, paragraph) position and
    the question ids are checked to match, so a misaligned pair of files raises instead of silently mislabelling.
    """
    q = json.loads(Path(query_file).read_text(encoding="utf-8"))["data"]
    c = json.loads(Path(corpus_file).read_text(encoding="utf-8"))["data"]
    if len(q) != len(c):
        raise ValueError(f"article count differs: {len(q)} vs {len(c)}; files are not parallel")
    chunks, questions, n = [], [], 0
    for ai, (qa, ca) in enumerate(zip(q, c)):
        if len(qa["paragraphs"]) != len(ca["paragraphs"]):
            raise ValueError(f"paragraph count differs in article {ai}")
        for pi, (qp, cp) in enumerate(zip(qa["paragraphs"], ca["paragraphs"])):
            doc = f"{name}-a{ai:03d}"
            chunks.append(_chunk(doc, pi + 1, cp["context"]))
            cp_ids = {x["id"] for x in cp["qas"]}
            for item in qp["qas"]:
                if item["id"] not in cp_ids:
                    raise ValueError(f"question id {item['id']} missing from corpus paragraph; files are not parallel")
                n += 1
                questions.append({"question_id": item["id"], "question": item["question"], "language": name,
                                  "expected_document": doc, "expected_page": pi + 1, "answerable_status": "answerable",
                                  "question_type": "benchmark", "difficulty": "n/a"})
    return chunks, questions


def miracl_retrieval(topics_tsv: Path, qrels_trec: Path, corpus_jsonl: Path, max_negatives: int = 20000, name: str = "miracl"):
    """MIRACL (TREC qrels + topics tsv + passage corpus jsonl with docid/title/text) -> (chunks, questions).

    The full Hindi corpus is large, so the corpus is restricted to every judged-relevant passage plus up to
    `max_negatives` other passages in file order. Document that subsampling when reporting: absolute numbers are
    NOT comparable with the official full-corpus MIRACL leaderboard.
    """
    topics = {}
    with open(topics_tsv, encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            topics[row[0]] = row[1]
    gold: dict[str, set[str]] = {}
    with open(qrels_trec, encoding="utf-8") as f:
        for line in f:
            qid, _, docid, rel = line.split()
            if int(rel) > 0:
                gold.setdefault(qid, set()).add(docid)
    needed = set().union(*gold.values()) if gold else set()
    chunks, extra, page_of = [], 0, {}
    with open(corpus_jsonl, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["docid"] in needed or extra < max_negatives:
                if r["docid"] not in needed:
                    extra += 1
                page_of[r["docid"]] = len(chunks) + 1
                chunks.append(_chunk(name, len(chunks) + 1, (r.get("title", "") + " " + r["text"]).strip()))
    questions = []
    for qid, docids in gold.items():
        pages = sorted(page_of[d] for d in docids if d in page_of)
        if qid in topics and pages:
            questions.append({"question_id": qid, "question": topics[qid], "language": name, "expected_document": name,
                              "expected_page": pages[0], "extra_evidence": [{"page": p} for p in pages[1:]],
                              "answerable_status": "answerable", "question_type": "benchmark", "difficulty": "n/a"})
    return chunks, questions


def safe_extract_zip(zip_path: Path, dest: Path) -> list[Path]:
    """Extract a downloaded (untrusted) zip without allowing path traversal ('../', absolute paths) or symlinks."""
    import zipfile

    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if dest != target and dest not in target.parents:
                raise ValueError(f"unsafe path in archive: {info.filename!r}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"symlink in archive: {info.filename!r}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                dst.write(src.read())
            out.append(target)
    return out


def find_files(root: Path, *needles: str) -> list[Path]:
    """All files under root whose path contains every needle (case-insensitive). Used because the exact layout of a
    downloaded dataset is verified at run time rather than assumed."""
    root = Path(root)
    return sorted(p for p in root.rglob("*") if p.is_file() and all(n.lower() in str(p).lower() for n in needles))
