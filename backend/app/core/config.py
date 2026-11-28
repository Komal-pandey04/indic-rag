from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"  # development | production | test
    secret_key: str = "change-me-in-production"
    access_token_expire_minutes: int = 60 * 24 * 7
    database_url: str = "sqlite:///./data/indigrag.db"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"

    # uploads / processing
    max_upload_mb: int = 50
    max_pages: int = 600
    processing_timeout_s: int = 1800
    chunk_chars: int = 900

    # storage
    storage_backend: str = "local"  # local | s3
    local_storage_dir: str = "./data/files"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = "auto"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    # vector store (Qdrant). qdrant_url empty -> embedded local mode at qdrant_path (":memory:" allowed)
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_path: str = "./data/qdrant"

    # embeddings: auto | hashing | sentence-transformers | gemini
    embedding_provider: str = "auto"
    embedding_model: str = "intfloat/multilingual-e5-large"  # or BAAI/bge-m3
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = 768
    reranker_model: str = ""  # e.g. BAAI/bge-reranker-v2-m3 (needs sentence-transformers)

    # LLM: auto | gemini | extractive
    llm_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"
    llm_timeout_s: int = 60

    # OCR
    ocr_enabled: bool = True
    ocr_langs: str = "eng+hin"
    ocr_dpi: int = 250
    tesseract_path: str = ""

    # speech
    stt_provider: str = "auto"  # auto | gemini | whisper | none
    whisper_model: str = "small"

    # rate limits (per user/IP per minute; in-process, use a shared store when scaling out)
    rate_limit_chat_per_min: int = 30
    rate_limit_upload_per_min: int = 10
    rate_limit_auth_per_min: int = 20

    @field_validator("secret_key")
    @classmethod
    def _secret(cls, v, info):
        return v

    @property
    def cors_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_prod and s.secret_key == "change-me-in-production":
        raise RuntimeError("SECRET_KEY must be set in production")
    return s
