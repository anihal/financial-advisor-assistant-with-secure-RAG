from __future__ import annotations

from langchain_ollama import ChatOllama, OllamaEmbeddings

from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider


class OllamaProvider(LLMProvider):
    """
    LLM provider backed by a local Ollama instance.

    Models are lazy-instantiated on first access and the same Settings object
    is reused, so this class is safe to cache at application level.

    Default models (overridable via .env):
      chat      → llama3.1
      embeddings → nomic-embed-text  (768-dim; set EMBEDDING_DIMENSIONS=768)
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._cfg = settings or get_settings()

    # ------------------------------------------------------------------
    # LLMProvider interface
    # ------------------------------------------------------------------

    def get_chat_model(self) -> ChatOllama:
        """
        Return a ChatOllama instance pointed at the configured Ollama host.

        `temperature` is left at its default (0.8) — callers can override it
        by calling `.with_config({"temperature": …})` on the returned object.
        """
        return ChatOllama(
            base_url=self._cfg.OLLAMA_BASE_URL,
            model=self._cfg.OLLAMA_MODEL,
        )

    def get_embeddings(self) -> OllamaEmbeddings:
        """
        Return an OllamaEmbeddings instance for the configured embedding model.

        Make sure EMBEDDING_DIMENSIONS in config matches the model's output:
          nomic-embed-text → 768
          mxbai-embed-large → 1024
        """
        return OllamaEmbeddings(
            base_url=self._cfg.OLLAMA_BASE_URL,
            model=self._cfg.OLLAMA_EMBED_MODEL,
        )

    @property
    def provider_name(self) -> str:
        return f"ollama/{self._cfg.OLLAMA_MODEL}"
