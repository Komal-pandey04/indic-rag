"""Human-review workflow for the QA dataset.

Draft rows become `verified` ONLY through apply_decisions(), which requires a named reviewer and an explicit decision.
Nothing here guesses or auto-approves. Decisions are per question group (base_id) for the answer/evidence, and per
language variant for the wording, so a Hindi speaker can check Hindi without vouching for the evidence page.
"""
from __future__ import annotations

import time
from collections import OrderedDict

DECISIONS = {"ok", "fix", "reject"}
SHEET_COLUMNS = [
    "base_id", "split", "question_type", "difficulty", "document", "page", "page_image",
    "q_en", "q_hi", "q_hinglish", "expected_answer", "evidence_text", "extra_evidence",
    # --- reviewer fills the columns below ---
    "reviewer", "base_decision", "fixed_answer", "fixed_page", "fixed_evidence",
    "en_decision", "fixed_q_en", "hi_decision", "fixed_q_hi", "hg_decision", "fixed_q_hinglish", "notes",
]
LANG_COL = {"en": ("en_decision", "fixed_q_en"), "hi": ("hi_decision", "fixed_q_hi"), "hinglish": ("hg_decision", "fixed_q_hinglish")}


def group_by_base(rows: list[dict]) -> "OrderedDict[str, dict[str, dict]]":
    g: "OrderedDict[str, dict[str, dict]]" = OrderedDict()
    for r in rows:
        g.setdefault(r["base_id"], {})[r["language"]] = r
    return g


def build_review_rows(rows: list[dict], image_dir: str = "pages") -> list[dict]:
    out = []
    for base_id, langs in group_by_base(rows).items():
        r = next(iter(langs.values()))
        doc, page = r["expected_document"], r["expected_page"]
        extra = "; ".join(f"p.{e['page']}: {e['evidence_text']}" for e in r.get("extra_evidence", []))
        row = {c: "" for c in SHEET_COLUMNS}
        row.update(base_id=base_id, split=r["split"], question_type=r["question_type"], difficulty=r["difficulty"],
                   document=doc, page=page or "", expected_answer=r["expected_answer"], evidence_text=r["evidence_text"],
                   extra_evidence=extra, q_en=langs.get("en", {}).get("question", ""),
                   q_hi=langs.get("hi", {}).get("question", ""), q_hinglish=langs.get("hinglish", {}).get("question", ""))
        if doc and page:
            row["page_image"] = f"{image_dir}/{doc.rsplit('.', 1)[0]}_p{page}.png"
        out.append(row)
    return out


def _clean(v) -> str:
    return (v or "").strip()


def validate_decisions(decisions: list[dict]) -> list[str]:
    """Return human-readable problems; an empty list means the sheet can be applied."""
    errs = []
    for d in decisions:
        bid = d.get("base_id", "?")
        decided = [k for k in ("base_decision", "en_decision", "hi_decision", "hg_decision") if _clean(d.get(k))]
        if not decided:
            continue  # untouched row stays draft
        if not _clean(d.get("reviewer")):
            errs.append(f"{bid}: a decision was entered but the 'reviewer' column is empty")
        for k in decided:
            if _clean(d[k]).lower() not in DECISIONS:
                errs.append(f"{bid}: {k} must be one of ok/fix/reject, got {d[k]!r}")
        for dec_col, fix_col in [("base_decision", "fixed_answer")] + list(LANG_COL.values()):
            if _clean(d.get(dec_col)).lower() == "fix" and not _clean(d.get(fix_col)) and dec_col != "base_decision":
                errs.append(f"{bid}: {dec_col}=fix but {fix_col} is empty")
        if _clean(d.get("base_decision")).lower() == "fix" and not any(
                _clean(d.get(c)) for c in ("fixed_answer", "fixed_page", "fixed_evidence")):
            errs.append(f"{bid}: base_decision=fix but no fixed_answer/fixed_page/fixed_evidence given")
        if _clean(d.get("fixed_page")) and not _clean(d["fixed_page"]).isdigit():
            errs.append(f"{bid}: fixed_page must be a number")
    return errs


def apply_decisions(rows: list[dict], decisions: list[dict], now: str | None = None) -> tuple[list[dict], dict]:
    """Return (updated rows, summary). A row is `verified` only if its base AND its own wording are accepted."""
    errs = validate_decisions(decisions)
    if errs:
        raise ValueError("; ".join(errs))
    now = now or time.strftime("%Y-%m-%dT%H:%M:%S")
    by_base = {d["base_id"]: d for d in decisions}
    out, summary = [], {"verified": 0, "rejected": 0, "still_draft": 0}
    for r in rows:
        r = dict(r)
        d = by_base.get(r["base_id"])
        base = _clean(d.get("base_decision")).lower() if d else ""
        dec_col, fix_col = LANG_COL[r["language"]]
        lang = _clean(d.get(dec_col)).lower() if d else ""
        if d and (base or lang):
            reviewer = _clean(d["reviewer"])
            if base == "fix":
                if _clean(d.get("fixed_answer")):
                    r["expected_answer"] = _clean(d["fixed_answer"])
                if _clean(d.get("fixed_page")):
                    r["expected_page"] = int(_clean(d["fixed_page"]))
                if _clean(d.get("fixed_evidence")):
                    r["evidence_text"] = _clean(d["fixed_evidence"])
            if lang == "fix":
                r["question"] = _clean(d[fix_col])
            if base == "reject" or lang == "reject":
                r["reviewer_status"] = "rejected"
            elif base in ("ok", "fix") and lang in ("ok", "fix"):
                r["reviewer_status"] = "verified"
            else:
                r["reviewer_status"] = "draft"   # base or this wording not yet checked
            if r["reviewer_status"] != "draft":
                r["reviewer"], r["reviewed_at"] = reviewer, now
                if _clean(d.get("notes")):
                    r["review_notes"] = _clean(d["notes"])
        summary[{"verified": "verified", "rejected": "rejected"}.get(r["reviewer_status"], "still_draft")] += 1
        out.append(r)
    return out, summary
