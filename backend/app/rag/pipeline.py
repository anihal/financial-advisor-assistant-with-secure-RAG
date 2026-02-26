"""
RAG pipeline — end-to-end retrieval helper used by the LangGraph agent.

This module is intentionally thin: it composes the retriever and embeddings
layer into a single ``retrieve_context`` coroutine that the agent's tool
nodes can call without knowing about the underlying database or embedding
model.

Will be fleshed out when the agent (app/agent/) is implemented.
"""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.retriever import RetrievedChunk, similarity_search


async def retrieve_context(
    db: AsyncSession,
    query: str,
    top_k: int | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """
    Retrieve the most relevant document chunks for *query*.

    This is the single entry-point the agent should call; the agent does not
    need to import from ``embeddings`` or ``retriever`` directly.
    """
    return await similarity_search(
        db,
        query,
        top_k=top_k,
        document_ids=document_ids,
    )


def format_context(chunks: list[RetrievedChunk]) -> str:
    """
    Format a list of retrieved chunks into a single context string for the
    LLM prompt.  Each chunk is prefixed with its 1-based rank and source.
    """
    if not chunks:
        return "No relevant context found."

    parts: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        page_num = chunk.metadata.get("page_number")
        location = f"page {page_num}" if page_num else f"doc {chunk.document_id}"
        parts.append(
            f"[{i}] ({location} | similarity={chunk.similarity:.2f})\n{chunk.chunk_text}"
        )
    return "\n\n---\n\n".join(parts)
