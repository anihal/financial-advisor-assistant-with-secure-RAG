from __future__ import annotations

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider


class OpenAIProvider(LLMProvider):
    """
    LLM provider backed by the OpenAI API.

    Requires OPENAI_API_KEY to be set in the environment / .env file.

    Default models (overridable via .env):
      chat       → gpt-4o-mini
      embeddings → text-embedding-3-small  (1536-dim)
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._cfg = settings or get_settings()
        self._validate()

    def _validate(self) -> None:
        if not self._cfg.OPENAI_API_KEY:
            raise ValueError(
                "OPENAI_API_KEY is not set. "
                "Add it to your .env file or set LLM_PROVIDER=ollama."
            )

    # ------------------------------------------------------------------
    # LLMProvider interface
    # ------------------------------------------------------------------

    def get_chat_model(self) -> ChatOpenAI:
        """
        Return a ChatOpenAI instance using the configured model.

        Streaming is disabled by default; enable it at call-site with
        `.with_config({"streaming": True})` or by passing `streaming=True`
        directly to the route handler.
        """
        return ChatOpenAI(
            api_key=self._cfg.OPENAI_API_KEY,
            model=self._cfg.OPENAI_MODEL,
        )

    def get_embeddings(self) -> OpenAIEmbeddings:
        """
        Return an OpenAIEmbeddings instance.

        text-embedding-3-small outputs 1536 dimensions by default. If you
        change OPENAI_EMBED_MODEL, update EMBEDDING_DIMENSIONS to match.
        """
        return OpenAIEmbeddings(
            api_key=self._cfg.OPENAI_API_KEY,
            model=self._cfg.OPENAI_EMBED_MODEL,
        )

    @property
    def provider_name(self) -> str:
        return f"openai/{self._cfg.OPENAI_MODEL}"
