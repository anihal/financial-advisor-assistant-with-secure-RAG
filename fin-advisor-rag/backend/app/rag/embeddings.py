from __future__ import annotations

import asyncio
import uuid
from typing import Sequence

from langchain_core.documents import Document as LCDocument
from langchain_core.embeddings import Embeddings
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DocumentChunk
from app.llm.factory import get_llm_provider

# ---------------------------------------------------------------------------
# Internal helper — run synchronous embedding in a thread so we don't block
# the event loop.  LangChain embedding models are sync by default.
# ---------------------------------------------------------------------------

async def _run_embed(model: Embeddings, texts: list[str]) -> list[list[float]]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, model.embed_documents, texts)


async def _run_embed_query(model: Embeddings, text: str) -> list[float]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, model.embed_query, text)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def embed_and_store(
    db: AsyncSession,
    document_id: uuid.UUID,
    chunks: Sequence[LCDocument],
    batch_size: int = 32,
) -> list[DocumentChunk]:
    """
    Embed every chunk and bulk-insert them into the ``document_chunks`` table.

    Processing is batched to respect rate limits (OpenAI) and memory bounds
    (Ollama).  All DB inserts happen inside the caller's active transaction —
    the caller (or ``get_db``) is responsible for committing.

    Args:
        db:          Active async session.
        document_id: UUID of the parent ``Document`` row.
        chunks:      LangChain Documents produced by ``ingestion.ingest_file``.
        batch_size:  Number of chunks to embed per API call.

    Returns:
        The list of flushed ``DocumentChunk`` ORM instances (IDs populated).
    """
    if not chunks:
        return []

    model = get_llm_provider().get_embeddings()
    texts = [chunk.page_content for chunk in chunks]
    stored: list[DocumentChunk] = []

    for batch_start in range(0, len(texts), batch_size):
        batch_texts = texts[batch_start : batch_start + batch_size]

        vectors: list[list[float]] = await _run_embed(model, batch_texts)

        for text, vector in zip(batch_texts, vectors):
            row = DocumentChunk(
                document_id=document_id,
                chunk_text=text,
                embedding=vector,
            )
            db.add(row)
            stored.append(row)

    # Flush assigns DB-generated values (id) without committing.
    await db.flush(stored)
    return stored


async def embed_query(query: str) -> list[float]:
    """
    Embed a single query string using the active LLM provider.

    Convenience wrapper used by the retriever so it doesn't need to import
    the factory directly.
    """
    model = get_llm_provider().get_embeddings()
    return await _run_embed_query(model, query)
