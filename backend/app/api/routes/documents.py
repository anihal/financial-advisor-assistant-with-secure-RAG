from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.document_service import (
    DocumentProcessingError,
    DuplicateDocumentError,
    EmptyDocumentError,
    UnsupportedDocumentError,
    delete_document,
    get_document,
    list_documents,
    upload_document,
)

router = APIRouter()

# Permitted MIME types.  We intentionally reject binary blobs that we cannot
# parse rather than failing silently during ingestion.
_ALLOWED_TYPES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "text/plain",
        "text/csv",
        "text/tab-separated-values",
        "text/markdown",
        "text/x-markdown",
        "text/html",
        "application/json",
        # Office formats
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # .xlsx
        "application/vnd.ms-excel.sheet.macroEnabled.12",  # .xlsm
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
        # Some browsers send a generic stream for CSV/Office uploads; the
        # extension-based parser registry is the real gate on file type.
        "application/octet-stream",
    }
)

_MAX_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    status: str
    file_hash: str


class DocumentListOut(BaseModel):
    total: int
    items: list[DocumentOut]


class DeleteOut(BaseModel):
    deleted: bool
    id: uuid.UUID


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/upload",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest a document",
    description=(
        "Accepts a PDF or plain-text file (≤ 20 MB), chunks it, generates "
        "vector embeddings, and stores everything ready for RAG retrieval. "
        "Duplicate uploads (same SHA-256 hash) are rejected with HTTP 409."
    ),
)
async def upload_document_route(
    file: Annotated[UploadFile, File(description="PDF or plain-text document")],
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    # ── Content-type guard ──────────────────────────────────────────────────
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in _ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"File type '{content_type}' is not supported. "
                f"Allowed types: {sorted(_ALLOWED_TYPES)}"
            ),
        )

    # ── Size guard (read size from headers if available) ───────────────────
    if file.size is not None and file.size > _MAX_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the 20 MB limit ({file.size} bytes).",
        )

    # ── Delegate to service ─────────────────────────────────────────────────
    try:
        doc = await upload_document(db=db, file=file)
    except DuplicateDocumentError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except UnsupportedDocumentError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
        )
    except (EmptyDocumentError, DocumentProcessingError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ingestion failed: {exc}",
        )

    return DocumentOut.model_validate(doc)


@router.get(
    "",
    response_model=DocumentListOut,
    summary="List all ingested documents",
)
async def list_documents_route(
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> DocumentListOut:
    docs = await list_documents(db, limit=limit, offset=offset)
    return DocumentListOut(total=len(docs), items=[DocumentOut.model_validate(d) for d in docs])


@router.get(
    "/{document_id}",
    response_model=DocumentOut,
    summary="Get a single document by ID",
)
async def get_document_route(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DocumentOut:
    doc = await get_document(db, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentOut.model_validate(doc)


@router.delete(
    "/{document_id}",
    response_model=DeleteOut,
    summary="Delete a document and all its chunks",
)
async def delete_document_route(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DeleteOut:
    deleted = await delete_document(db, document_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DeleteOut(deleted=True, id=document_id)
