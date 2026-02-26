from __future__ import annotations

from functools import lru_cache
from typing import List, Literal

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Application
    # ------------------------------------------------------------------ #
    APP_NAME: str = "Financial Advisor RAG API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    # ------------------------------------------------------------------ #
    # Database
    # ------------------------------------------------------------------ #
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://finuser:finpassword@localhost:5432/findb",
        description="Async SQLAlchemy connection string (asyncpg driver).",
    )

    # ------------------------------------------------------------------ #
    # LLM provider
    # ------------------------------------------------------------------ #
    LLM_PROVIDER: Literal["ollama", "openai"] = "ollama"

    # Ollama
    # When running inside Docker, use host.docker.internal so the container
    # can reach the Mac-native Ollama app (Metal GPU).  For fully local runs
    # (e.g. running uvicorn directly on the host), localhost:11434 works.
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "gpt-oss:20b"
    OLLAMA_EMBED_MODEL: str = "nomic-embed-text"

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_EMBED_MODEL: str = "text-embedding-3-small"

    # ------------------------------------------------------------------ #
    # Security / Auth
    # ------------------------------------------------------------------ #
    SECRET_KEY: str = Field(
        default="change-me-in-production-use-openssl-rand-hex-32",
        description="JWT signing secret. Override via SECRET_KEY env var.",
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ------------------------------------------------------------------ #
    # CORS
    # ------------------------------------------------------------------ #
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, value: str | List[str]) -> List[str]:
        """Allow comma-separated string or a JSON list from env."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    # ------------------------------------------------------------------ #
    # RAG
    # ------------------------------------------------------------------ #
    # chunk_size=1000 keeps paragraphs intact; overlap=200 bridges split boundaries.
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    # k=10 retrieves ~10 pages of context — wide enough for deep financial PDFs.
    RETRIEVER_TOP_K: int = 10
    # nomic-embed-text → 768  |  text-embedding-3-small → 1536
    EMBEDDING_DIMENSIONS: int = 768


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings singleton — safe to call anywhere."""
    return Settings()
