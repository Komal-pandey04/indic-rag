"""Central configuration. Models are env-overridable so they can be swapped and compared in experiments."""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(os.environ.get("INDICRAG_ROOT", Path(__file__).resolve().parents[2]))


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader so `uvicorn` picks up keys without Docker. Real environment variables win."""
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                os.environ.setdefault(k.strip(), v)
    except OSError:
        pass


_load_dotenv(ROOT / ".env")


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("INDICRAG_DATA", ROOT / "data")))
    pages_file: str = os.environ.get("INDICRAG_PAGES", "processed/all_pages.jsonl")
    index_dir: Path = field(default_factory=lambda: ROOT / "indexes")
    # Dense embedding candidates to compare (all multilingual). Default = strongest candidate;
    # the baseline from the project brief is kept for the ablation.
    dense_model: str = os.environ.get("INDICRAG_DENSE_MODEL", "BAAI/bge-m3")
    baseline_dense_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    reranker_model: str = os.environ.get("INDICRAG_RERANKER", "BAAI/bge-reranker-v2-m3")
    chunk_words: int = int(os.environ.get("INDICRAG_CHUNK_WORDS", 200))
    chunk_overlap: int = int(os.environ.get("INDICRAG_CHUNK_OVERLAP", 40))
    top_k: int = 5
    rrf_k: int = 60
    # Abstention thresholds: heuristics, MUST be tuned on the dev set (never on test).
    min_term_coverage: float = 0.34
    # LLM (optional). Key is read from the backend environment only.
    llm_model: str = os.environ.get("INDICRAG_LLM_MODEL", "claude-sonnet-5-5")
    llm_api_key: str | None = os.environ.get("ANTHROPIC_API_KEY")


settings = Settings()
