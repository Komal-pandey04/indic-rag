import math


def recall_at_k(ranked_relevance: list[bool], k: int) -> float:
    return 1.0 if any(ranked_relevance[:k]) else 0.0  # single-relevant-set recall (hit rate)


def mrr(ranked_relevance: list[bool]) -> float:
    for i, r in enumerate(ranked_relevance, 1):
        if r:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked_relevance: list[bool], k: int) -> float:
    dcg = sum((1.0 if r else 0.0) / math.log2(i + 2) for i, r in enumerate(ranked_relevance[:k]))
    ideal_n = min(sum(ranked_relevance), k) or 0
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_n))
    return dcg / idcg if idcg else 0.0


def prf1(pred: set, gold: set) -> dict:
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return {"precision": p, "recall": r, "f1": (2 * p * r / (p + r)) if p + r else 0.0}


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")
