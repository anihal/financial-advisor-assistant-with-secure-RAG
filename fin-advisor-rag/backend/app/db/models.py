from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import get_settings

_settings = get_settings()
EMBEDDING_DIM: int = _settings.EMBEDDING_DIMENSIONS


# ---------------------------------------------------------------------------
# Declarative base (SQLAlchemy 2.0)
# ---------------------------------------------------------------------------
class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------
class Document(Base):
    """Represents a raw uploaded file (PDF, CSV, etc.)."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        pg.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    upload_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    # pending | processing | ready | error
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="pending"
    )
    # SHA-256 hex digest — prevents duplicate ingestion
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)

    # Relationship
    chunks: Mapped[List["DocumentChunk"]] = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Document id={self.id} filename={self.filename!r} status={self.status!r}>"


# ---------------------------------------------------------------------------
# DocumentChunk
# ---------------------------------------------------------------------------
class DocumentChunk(Base):
    """
    A sub-section of a Document, stored with its text and pgvector embedding.
    The `embedding` column uses pgvector's Vector type; dimension is read from
    settings (default 1536 for OpenAI, 768 for nomic-embed-text).
    """

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        pg.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        pg.UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Optional[List[float]]] = mapped_column(
        Vector(EMBEDDING_DIM), nullable=True
    )

    # Relationship (back-reference to parent document)
    document: Mapped["Document"] = relationship(
        "Document", back_populates="chunks"
    )

    def __repr__(self) -> str:
        return f"<DocumentChunk id={self.id} document_id={self.document_id}>"


# ---------------------------------------------------------------------------
# AuditLog
# ---------------------------------------------------------------------------
class AuditLog(Base):
    """
    Immutable record of every agent interaction for compliance and traceability.
    `retrieved_document_ids` stores the UUIDs of the DocumentChunks that were
    surfaced during retrieval for the given query.
    """

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        pg.UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    user_query: Mapped[str] = mapped_column(Text, nullable=False)
    llm_response: Mapped[str] = mapped_column(Text, nullable=False)
    # Array of DocumentChunk UUIDs used to generate the response
    retrieved_document_ids: Mapped[Optional[List[uuid.UUID]]] = mapped_column(
        pg.ARRAY(pg.UUID(as_uuid=True)), nullable=True
    )
    # query | summarize | email | report
    action_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="query", index=True
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog id={self.id} action={self.action_type!r} "
            f"ts={self.timestamp}>"
        )
