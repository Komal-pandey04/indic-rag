"""Builds a speech-friendly copy of an answer. The written answer is never modified."""
import re

_ABBR = {"CGPA": "C G P A", "AY": "academic year", "SOL": "S O L", "POSH": "P O S H", "UFM": "U F M"}


def to_speech_text(answer: str) -> str:
    t = answer
    t = re.sub(r"\[D(\d+)\]", "", t)                      # citation labels are not read aloud
    t = re.sub(r"[*_`#>]+", "", t)                         # markdown
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)         # [text](url) -> text
    t = re.sub(r"(?m)^\s*[-•]\s+", "", t)
    t = re.sub(r"\bp\.\s*(\d+)", r"page \1", t)            # "p.5" -> "page 5"
    for k, v in _ABBR.items():
        t = re.sub(rf"\b{k}\b", v, t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", t)   # numbers preserved, symbol spoken
    t = re.sub(r"\s{2,}", " ", t).strip()
    return t
