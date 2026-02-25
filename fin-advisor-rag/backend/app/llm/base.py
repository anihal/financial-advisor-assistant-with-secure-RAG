from __future__ import annotations

from abc import ABC, abstractmethod

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel


class LLMProvider(ABC):
    """
    Abstract base class for LLM provider implementations.

    All concrete providers (Ollama, OpenAI, …) must implement both methods
    and return objects that satisfy the LangChain core contracts so the rest
    of the codebase stays provider-agnostic.
    """

    @abstractmethod
    def get_chat_model(self) -> BaseChatModel:
        """
        Return a configured chat model ready to accept LangChain messages.

        The returned object must implement `BaseChatModel` so it can be
        composed directly into LCEL chains and LangGraph nodes.
        """

    @abstractmethod
    def get_embeddings(self) -> Embeddings:
        """
        Return a configured embeddings model.

        The returned object must implement `Embeddings` (`embed_documents` /
        `embed_query`) so it can be swapped into any LangChain vector-store
        or retriever without further changes.
        """

    # ------------------------------------------------------------------
    # Convenience helpers (optional override)
    # ------------------------------------------------------------------

    @property
    def provider_name(self) -> str:
        """Human-readable provider identifier — used in logs / health checks."""
        return self.__class__.__name__
