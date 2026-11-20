"""Loading page records and page-aware chunking with source metadata preserved."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class Chunk:
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_text: str
    word_count: int
    source_reference: str


def load_pages(path: Path) -> list[dict]:
    """Read all_pages.jsonl. Tolerates the key variants used by different ingestion scripts."""
    pages = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            pages.append({
                "document_id": r.get("document_id") or r.get("doc_id") or r.get("document_name"),
                "document_name": r.get("document_name") or r.get("file_name") or r.get("document_id"),
                "page_number": int(r.get("page_number") or r.get("page") or 0),
                "page_text": r.get("page_text") or r.get("text") or "",
                "extraction_method": r.get("extraction_method", "unknown"),
                "manual_review_status": r.get("manual_review_status", "pending"),
            })
    return pages


_SENT = re.compile(r"(?<=[.!?।])\s+|\n{2,}")
_NOISE = re.compile(r"[^\w\sऀ-ॿ.,;:%()/\-₹$&'\"]")


def ocr_noise_ratio(text: str) -> float:
    """Share of characters that look like OCR garbage. Used to flag pages for manual review."""
    if not text:
        return 1.0
    return len(_NOISE.findall(text)) / max(len(text), 1)


def chunk_pages(pages: list[dict], max_words: int = 200, overlap: int = 40) -> list[Chunk]:
    """Chunk within a page on sentence boundaries so conditions/numbers are not cut mid-sentence.

    Chunks never span pages, so every chunk has an exact page citation.
    Exact-duplicate chunks are dropped.
    """
    chunks: list[Chunk] = []
    seen: set[str] = set()
    for p in pages:
        sents = [s.strip() for s in _SENT.split(p["page_text"]) if s and s.strip()]
        buf: list[str] = []
        count = 0
        idx = 0

        def flush():
            nonlocal idx, buf, count
            if not buf:
                return
            text = " ".join(buf)
            h = hashlib.md5(text.lower().encode()).hexdigest()
            if h not in seen:
                seen.add(h)
                cid = f"{p['document_id']}::p{p['page_number']}::c{idx}"
                chunks.append(Chunk(cid, p["document_id"], p["document_name"], p["page_number"], text,
                                    len(text.split()), f"{p['document_name']}, p.{p['page_number']}"))
                idx += 1

        for s in sents:
            w = len(s.split())
            if buf and count + w > max_words:
                flush()
                # carry overlap (whole trailing sentences up to `overlap` words)
                tail, n = [], 0
                for t in reversed(buf):
                    n += len(t.split())
                    if n > overlap:
                        break
                    tail.insert(0, t)
                buf, count = tail, sum(len(t.split()) for t in tail)
            buf.append(s)
            count += w
        flush()
    return chunks


def save_chunks(chunks: list[Chunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
