from __future__ import annotations

import uuid
from typing import List, Literal, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog

ActionType = Literal["query", "summarize", "email", "report"]


async def log_audit_entry(
    db: AsyncSession,
    *,
    user_query: str,
    llm_response: str,
    action_type: ActionType = "query",
    retrieved_document_ids: Optional[List[uuid.UUID]] = None,
) -> AuditLog:
    """
    Persist a single audit record to the database.

    Intended to be called inside an active request/session context.
    The caller is responsible for the surrounding transaction commit
    (handled automatically by `get_db` in session.py).

    Args:
        db: Active async SQLAlchemy session (injected via `Depends(get_db)`).
        user_query: The raw query submitted by the user.
        llm_response: The final text response returned by the LLM.
        action_type: One of 'query', 'summarize', 'email', 'report'.
        retrieved_document_ids: UUIDs of DocumentChunks used during retrieval.

    Returns:
        The newly created and flushed `AuditLog` ORM instance.
    """
    entry = AuditLog(
        user_query=user_query,
        llm_response=llm_response,
        action_type=action_type,
        retrieved_document_ids=retrieved_document_ids or [],
    )
    db.add(entry)
    # flush writes the row and populates `entry.id` / `entry.timestamp`
    # without committing the surrounding transaction.
    await db.flush([entry])
    return entry
