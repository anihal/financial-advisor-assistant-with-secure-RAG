from __future__ import annotations

import hashlib
import uuid

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, DocumentChunk
from app.rag.embeddings import embed_and_store
from app.rag.ingestion import ingest_file
from app.rag.parsing import ParserDependencyError, UnsupportedFileTypeError


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class DuplicateDocumentError(Exception):
    """Raised when a file with the same SHA-256 hash already exists in the DB."""

    def __init__(self, existing_id: uuid.UUID, filename: str) -> None:
        self.existing_id = existing_id
        super().__init__(
            f"Document '{filename}' already ingested as id={existing_id}. "
            "Re-upload is not permitted; reference the existing document."
        )


class EmptyDocumentError(Exception):
    """Raised when the uploaded file contains no extractable text."""


class UnsupportedDocumentError(Exception):
    """Raised when no parser is registered for the uploaded file type."""


class DocumentProcessingError(Exception):
    """Raised when parsing fails for an environmental reason (e.g. a missing
    optional dependency) rather than because the file itself is empty."""


# ---------------------------------------------------------------------------
# Upload / ingestion
# ---------------------------------------------------------------------------

async def upload_document(
    db: AsyncSession,
    file: UploadFile,
) -> Document:
    """
    Full end-to-end ingestion pipeline for a single uploaded file.

    Steps
    -----
    1. Read bytes and compute SHA-256 hash.
    2. Reject duplicates (same hash already in DB).
    3. Persist a ``Document`` row with ``status='processing'``.
    4. Split the file into text chunks (``ingest_file``).
    5. Embed each chunk and store as ``DocumentChunk`` rows.
    6. Mark the ``Document`` as ``'ready'`` (or ``'error'`` on failure).

    All DB writes happen inside the caller's transaction; ``get_db`` in
    ``session.py`` commits on success and rolls back on exception.

    Args:
        db:   Active async SQLAlchemy session (from ``Depends(get_db)``).
        file: FastAPI ``UploadFile`` from the multipart form field.

    Returns:
        The fully persisted ``Document`` ORM object.

    Raises:
        DuplicateDocumentError: If an identical file has already been ingested.
        EmptyDocumentError:     If the file yields no extractable text.
        ValueError:             If the filename or content type is unusable.
    """
    content: bytes = await file.read()
    filename: str = file.filename or "unknown"
    file_hash: str = hashlib.sha256(content).hexdigest()

    # ── 1. Duplicate guard ──────────────────────────────────────────────────
    existing: Document | None = await db.scalar(
        select(Document).where(Document.file_hash == file_hash)
    )
    if existing is not None:
        raise DuplicateDocumentError(existing_id=existing.id, filename=filename)

    # ── 2. Create Document row ──────────────────────────────────────────────
    doc = Document(filename=filename, file_hash=file_hash, status="processing")
    db.add(doc)
    await db.flush([doc])  # populate doc.id

    # ── 3. Ingest (parse + split) ───────────────────────────────────────────
    try:
        chunks = ingest_file(content=content, filename=filename)
    except UnsupportedFileTypeError as exc:
        # Subclass of ValueError — must be caught first.
        doc.status = "error"
        raise UnsupportedDocumentError(str(exc)) from exc
    except ParserDependencyError as exc:
        doc.status = "error"
        raise DocumentProcessingError(str(exc)) from exc
    except ValueError as exc:
        doc.status = "error"
        raise EmptyDocumentError(str(exc)) from exc

    # ── 4. Embed and store chunks ───────────────────────────────────────────
    try:
        await embed_and_store(db=db, document_id=doc.id, chunks=chunks)
        doc.status = "ready"
    except Exception:
        doc.status = "error"
        raise

    return doc


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------

async def get_document(db: AsyncSession, document_id: uuid.UUID) -> Document | None:
    """Return a single Document by primary key, or None if not found."""
    return await db.get(Document, document_id)


async def list_documents(
    db: AsyncSession,
    limit: int = 50,
    offset: int = 0,
) -> list[Document]:
    """Return a paginated list of documents ordered by upload time (newest first)."""
    from sqlalchemy import desc

    result = await db.execute(
        select(Document)
        .order_by(desc(Document.upload_timestamp))
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all())


async def delete_document(db: AsyncSession, document_id: uuid.UUID) -> bool:
    """
    Delete a document and all its chunks (cascade handled by DB).

    Returns ``True`` if the document existed and was deleted, ``False``
    if it was not found.
    """
    doc = await db.get(Document, document_id)
    if doc is None:
        return False
    await db.delete(doc)
    return True
