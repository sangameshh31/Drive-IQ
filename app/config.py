from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "DriveIQ"
    app_tagline: str = "Intelligent Assistance for Every Journey."
    driveiq_env: str = Field(default="development", alias="DRIVEIQ_ENV")
    driveiq_demo_mode: bool = Field(default=True, alias="DRIVEIQ_DEMO_MODE")
    driveiq_log_level: str = Field(default="INFO", alias="DRIVEIQ_LOG_LEVEL")

    # Gemini
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    gemini_model: str = Field(default="gemini-flash-latest", alias="GEMINI_MODEL")

    # Paths
    driveiq_data_dir: str = Field(default="./data", alias="DRIVEIQ_DATA_DIR")
    driveiq_vector_dir: str = Field(default="./vector_store", alias="DRIVEIQ_VECTOR_DIR")

    # RAG
    rag_top_k: int = Field(default=4, alias="RAG_TOP_K")
    rag_min_score: float = Field(default=0.25, alias="RAG_MIN_SCORE")
    rag_chunk_size: int = Field(default=900, alias="RAG_CHUNK_SIZE")
    rag_chunk_overlap: int = Field(default=150, alias="RAG_CHUNK_OVERLAP")
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"

    # OCR
    ocr_default_langs: str = Field(default="en", alias="OCR_DEFAULT_LANGS")
    ocr_max_image_mb: int = Field(default=8, alias="OCR_MAX_IMAGE_MB")

    # API
    api_host: str = Field(default="127.0.0.1", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")
    frontend_origin: str = Field(default="http://localhost:8501", alias="FRONTEND_ORIGIN")
    cors_origins: str = Field(default="", alias="CORS_ORIGINS")

    @property
    def allowed_origins(self) -> list[str]:
        origins = [
            "http://localhost:8501",
            "http://127.0.0.1:8501",
            self.frontend_origin,
        ]
        if self.cors_origins.strip():
            origins.extend([o.strip() for o in self.cors_origins.split(",") if o.strip()])
        # de-dupe while preserving order
        seen: set[str] = set()
        out: list[str] = []
        for o in origins:
            if o and o not in seen:
                seen.add(o)
                out.append(o)
        return out

    @property
    def base_dir(self) -> Path:
        return BASE_DIR

    @property
    def data_dir(self) -> Path:
        p = (BASE_DIR / self.driveiq_data_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def manuals_dir(self) -> Path:
        p = self.data_dir / "manuals"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def uploads_dir(self) -> Path:
        p = self.data_dir / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def evaluation_dir(self) -> Path:
        p = self.data_dir / "evaluation"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def vector_dir(self) -> Path:
        p = (BASE_DIR / self.driveiq_vector_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def db_path(self) -> Path:
        return self.data_dir / "driveiq.db"

    @property
    def faiss_index_path(self) -> Path:
        return self.vector_dir / "index.faiss"

    @property
    def faiss_meta_path(self) -> Path:
        return self.vector_dir / "metadata.json"

    @property
    def resolved_gemini_api_key(self) -> str:
        """Prefer GEMINI_API_KEY; fall back to GOOGLE_API_KEY for SDK compatibility."""
        gemini = (self.gemini_api_key or "").strip()
        if gemini:
            return gemini
        return (self.google_api_key or "").strip()

    @property
    def gemini_configured(self) -> bool:
        return bool(self.resolved_gemini_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
