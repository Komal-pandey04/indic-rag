"""Metrics. Every function is pure so results are reproducible; nothing here fabricates numbers."""
from __future__ import annotations

import re
from collections import Counter

from .nlp import tokenize


import math


def _gold_set(gold) -> set:
    """Accepts one (document, page) tuple or an iterable of them."""
    if isinstance(gold, tuple) and len(gold) == 2 and isinstance(gold[0], str):
        return {gold}
    return set(gold)


def page_ranking(hits) -> list[tuple[str, int]]:
    """Chunk hits -> page-level ranking (first occurrence of each page kept). Several chunks from one page must not
    fill the top-k, so all retrieval metrics here are PAGE-level."""
    seen, out = set(), []
    for h in hits:
        key = (h.chunk.document_name, h.chunk.page_number)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def hit_at_k(ranked, gold, k: int) -> float:
    return float(bool(_gold_set(gold) & set(ranked[:k])))


def recall_at_k(ranked, gold, k: int) -> float:
    g = _gold_set(gold)
    return len(g & set(ranked[:k])) / len(g) if g else 0.0


def reciprocal_rank(ranked, gold) -> float:
    g = _gold_set(gold)
    for i, r in enumerate(ranked, 1):
        if r in g:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked, gold, k: int = 10) -> float:
    """Binary-relevance nDCG@k over pages."""
    g = _gold_set(gold)
    dcg = sum(1.0 / math.log2(i + 2) for i, r in enumerate(ranked[:k]) if r in g)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(g), k)))
    return dcg / idcg if idcg else 0.0


def _norm(s: str) -> list[str]:
    return tokenize(re.sub(r"\[D\d+\]", "", s))


def exact_match(pred: str, gold: str) -> float:
    return float(_norm(pred) == _norm(gold))


def token_f1(pred: str, gold: str) -> float:
    p, g = _norm(pred), _norm(gold)
    common = sum((Counter(p) & Counter(g)).values())
    if not p or not g or common == 0:
        return 0.0
    pr, rc = common / len(p), common / len(g)
    return 2 * pr * rc / (pr + rc)


def abstention_metrics(rows: list[dict]) -> dict:
    """rows: {'answerable': bool (gold), 'abstained': bool (system)}. Positive class = abstain."""
    tp = sum(1 for r in rows if not r["answerable"] and r["abstained"])
    fp = sum(1 for r in rows if r["answerable"] and r["abstained"])
    fn = sum(1 for r in rows if not r["answerable"] and not r["abstained"])
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    unans = [r for r in rows if not r["answerable"]]
    far = sum(1 for r in unans if not r["abstained"]) / len(unans) if unans else 0.0
    return {"precision": prec, "recall": rec, "f1": f1, "false_answer_rate": far}


def citation_correct(cited: list[dict], gold: tuple[str, int]) -> float:
    """Fraction of citations pointing at the gold document+page. 0 if no citations."""
    if not cited:
        return 0.0
    return sum(1 for c in cited if (c["document"], c["page"]) == gold) / len(cited)


def gold_pages(q: dict) -> set:
    """Primary evidence page plus any extra pages (cross-page questions)."""
    doc = q["expected_document"]
    return {(doc, int(q["expected_page"]))} | {(doc, int(e["page"])) for e in q.get("extra_evidence", [])}


def evaluate_retriever(retriever, questions: list[dict], ks=(1, 3, 5), query_fn=lambda q: q["question"], ndcg_k: int = 10) -> dict:
    """Page-level retrieval metrics on ANSWERABLE questions only (unanswerable ones are scored by abstention metrics).
    Returns overall plus breakdowns by language, question_type and difficulty."""
    depth = max(max(ks), ndcg_k) * 3  # fetch extra chunks so dedup to pages still yields ndcg_k pages

    def run(qs):
        qs = [q for q in qs if q.get("answerable_status") == "answerable"]
        if not qs:
            return {"n": 0}
        acc = {f"hit@{k}": 0.0 for k in ks}
        acc.update({f"recall@{k}": 0.0 for k in ks})
        acc.update({"mrr": 0.0, f"ndcg@{ndcg_k}": 0.0, "mean_latency_ms": 0.0})
        for q in qs:
            res = retriever.search(query_fn(q), depth)
            ranked = page_ranking(res.hits)
            g = gold_pages(q)
            for k in ks:
                acc[f"hit@{k}"] += hit_at_k(ranked, g, k)
                acc[f"recall@{k}"] += recall_at_k(ranked, g, k)
            acc["mrr"] += reciprocal_rank(ranked, g)
            acc[f"ndcg@{ndcg_k}"] += ndcg_at_k(ranked, g, ndcg_k)
            acc["mean_latency_ms"] += res.latency_ms
        out = {k: v / len(qs) for k, v in acc.items()}
        out["n"] = len(qs)
        return out

    def by(field):
        vals = sorted({q.get(field, "?") for q in questions if q.get("answerable_status") == "answerable"})
        return {v: run([q for q in questions if q.get(field) == v]) for v in vals}

    return {"overall": run(questions), "by_language": by("language"), "by_type": by("question_type"),
            "by_difficulty": by("difficulty")}
