from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.llm.base import LLMProvider

# Supported provider keys → concrete class (imported lazily to avoid loading
# heavy dependencies until the provider is actually needed).
_PROVIDER_MAP: dict[str, str] = {
    "ollama": "app.llm.ollama_provider.OllamaProvider",
    "openai": "app.llm.openai_provider.OpenAIProvider",
}


def _load_provider_class(dotted_path: str) -> type[LLMProvider]:
    """Import and return the provider class from its dotted module path."""
    module_path, class_name = dotted_path.rsplit(".", 1)
    import importlib

    module = importlib.import_module(module_path)
    cls: type[LLMProvider] = getattr(module, class_name)
    return cls


@lru_cache(maxsize=1)
def get_llm_provider() -> LLMProvider:
    """
    Return the application-wide LLM provider singleton.

    The provider is determined by the `LLM_PROVIDER` setting ('ollama' or
    'openai') and cached after the first call — constructing a new chat model
    or embeddings object on every request would be wasteful.

    Usage in a FastAPI route::

        from app.llm.factory import get_llm_provider

        @router.post("/chat")
        async def chat(provider: LLMProvider = Depends(get_llm_provider)):
            model = provider.get_chat_model()
            ...

    Or as a plain function call anywhere else::

        provider = get_llm_provider()
        embeddings = provider.get_embeddings()
    """
    settings = get_settings()
    provider_key = settings.LLM_PROVIDER.lower()

    if provider_key not in _PROVIDER_MAP:
        supported = ", ".join(f"'{k}'" for k in _PROVIDER_MAP)
        raise ValueError(
            f"Unknown LLM_PROVIDER={provider_key!r}. "
            f"Supported values: {supported}."
        )

    cls = _load_provider_class(_PROVIDER_MAP[provider_key])
    return cls(settings)
