from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import DocumentChunk
from app.rag.embeddings import embed_query

_settings = get_settings()


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class RetrievedChunk:
    """A single search result returned by the retriever."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    chunk_text: str
    # cosine_distance ∈ [0, 2]; 0 = identical, 2 = opposite
    distance: float
    # Mirror of metadata stored at ingestion time (source filename, index …)
    metadata: dict = field(default_factory=dict)

    @property
    def similarity(self) -> float:
        """Convert cosine distance to a [−1, 1] similarity score."""
        return 1.0 - self.distance


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def similarity_search(
    db: AsyncSession,
    query: str,
    top_k: int | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """
    Embed *query* and return the most similar chunks from the vector store.

    Uses pgvector's ``<=>`` (cosine distance) operator for the ranking.
    Results are ordered ascending by distance — the first element is the
    most relevant chunk.

    Args:
        db:           Active async session.
        query:        Natural-language query string.
        top_k:        Number of results to return (defaults to
                      ``settings.RETRIEVER_TOP_K``).
        document_ids: Optional allow-list of ``Document.id`` values — when
                      provided, only chunks belonging to those documents are
                      searched.  Useful for per-user document scoping.

    Returns:
        List of ``RetrievedChunk`` dataclasses sorted by ascending distance.
    """
    k = top_k if top_k is not None else _settings.RETRIEVER_TOP_K

    # 1. Embed the query (runs in thread executor — non-blocking).
    query_vector: list[float] = await embed_query(query)

    # 2. Build the SELECT with pgvector distance ordering.
    dist_col = DocumentChunk.embedding.cosine_distance(query_vector).label("distance")

    stmt = select(DocumentChunk, dist_col).order_by(dist_col).limit(k)

    # Optional document-level filter (e.g. user's private docs only).
    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    # 3. Execute and hydrate result objects.
    rows = (await db.execute(stmt)).all()

    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            chunk_text=chunk.chunk_text,
            distance=float(distance),
        )
        for chunk, distance in rows
    ]


async def similarity_search_with_threshold(
    db: AsyncSession,
    query: str,
    max_distance: float = 0.4,
    top_k: int | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """
    Like ``similarity_search`` but filters out chunks above *max_distance*.

    A cosine distance of 0.4 corresponds roughly to a similarity of 0.6,
    which is a reasonable cut-off for financially relevant content.
    """
    results = await similarity_search(
        db, query, top_k=top_k, document_ids=document_ids
    )
    return [r for r in results if r.distance <= max_distance]
