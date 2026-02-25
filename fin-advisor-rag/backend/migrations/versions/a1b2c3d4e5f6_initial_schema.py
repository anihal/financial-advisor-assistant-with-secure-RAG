"""initial schema

Revision ID: a1b2c3d4e5f6
Revises:
Create Date: 2026-02-25 00:00:00.000000

Creates:
  - pgvector extension
  - documents table
  - document_chunks table  (with Vector embedding column)
  - audit_logs table       (with UUID ARRAY column)
"""
from __future__ import annotations

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

# pgvector custom type helper
from pgvector.sqlalchemy import Vector

from app.core.config import get_settings

_EMBEDDING_DIM: int = get_settings().EMBEDDING_DIMENSIONS

# ---------------------------------------------------------------------------
# Revision identifiers
# ---------------------------------------------------------------------------
revision: str = "a1b2c3d4e5f6"
down_revision = None
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------
def upgrade() -> None:
    # 1. Enable pgvector extension (idempotent)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # 2. documents
    op.create_table(
        "documents",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            default=uuid.uuid4,
        ),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column(
            "upload_timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("file_hash", sa.String(64), nullable=False),
    )
    op.create_index("ix_documents_upload_timestamp", "documents", ["upload_timestamp"])
    op.create_unique_constraint("uq_documents_file_hash", "documents", ["file_hash"])

    # 3. document_chunks
    op.create_table(
        "document_chunks",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            default=uuid.uuid4,
        ),
        sa.Column(
            "document_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_text", sa.Text, nullable=False),
        sa.Column("embedding", Vector(_EMBEDDING_DIM), nullable=True),
    )
    op.create_index(
        "ix_document_chunks_document_id", "document_chunks", ["document_id"]
    )

    # 4. audit_logs
    op.create_table(
        "audit_logs",
        sa.Column(
            "id",
            pg.UUID(as_uuid=True),
            primary_key=True,
            default=uuid.uuid4,
        ),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("user_query", sa.Text, nullable=False),
        sa.Column("llm_response", sa.Text, nullable=False),
        sa.Column(
            "retrieved_document_ids",
            pg.ARRAY(pg.UUID(as_uuid=True)),
            nullable=True,
        ),
        sa.Column(
            "action_type", sa.String(50), nullable=False, server_default="query"
        ),
    )
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])
    op.create_index("ix_audit_logs_action_type", "audit_logs", ["action_type"])


# ---------------------------------------------------------------------------
# Downgrade
# ---------------------------------------------------------------------------
def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("document_chunks")
    op.drop_table("documents")
    # Keep the extension — other apps may depend on it.
    # op.execute("DROP EXTENSION IF EXISTS vector")
