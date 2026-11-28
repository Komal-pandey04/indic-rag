from dataclasses import dataclass

from app.pdf_processing.text_utils import sentence_spans, span_text


@dataclass
class Chunk:
    page_number: int
    index: int
    text: str
    word_start: int
    word_end: int


def chunk_page(page_number: int, words: list[list], target_chars: int = 900, start_index: int = 0) -> list[Chunk]:
    """Sentence-aware chunks that never cross pages (so every chunk has exactly one page citation).
    The last sentence of a chunk is repeated at the start of the next one (overlap) when it is short."""
    spans = sentence_spans(words)
    chunks, cur = [], []
    cur_len = 0

    def flush():
        nonlocal cur, cur_len
        if cur:
            a, b = cur[0][0], cur[-1][1]
            chunks.append(Chunk(page_number, start_index + len(chunks), span_text(words, a, b), a, b))
        last = cur[-1] if cur else None
        cur = [last] if last and (last[1] - last[0]) <= 30 and len(span_text(words, *last)) < 200 else []
        cur_len = sum(len(span_text(words, a, b)) for a, b in cur)

    for sp in spans:
        L = len(span_text(words, *sp))
        if cur and cur_len + L > target_chars:
            flush()
        cur.append(sp)
        cur_len += L
    if cur:
        a, b = cur[0][0], cur[-1][1]
        if not chunks or b > chunks[-1].word_end:  # skip a tail that is only overlap
            chunks.append(Chunk(page_number, start_index + len(chunks), span_text(words, a, b), a, b))
    return [c for c in chunks if c.text.strip()]
