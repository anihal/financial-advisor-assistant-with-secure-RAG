from __future__ import annotations

import io
from pathlib import Path
from typing import Sequence

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document as LCDocument

from app.core.config import get_settings

_settings = get_settings()

# File types we can load; everything else is treated as UTF-8 text.
_PDF_SUFFIXES = {".pdf"}
_TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".html", ".rst"}


# ---------------------------------------------------------------------------
# Private loaders
# ---------------------------------------------------------------------------

def _load_pdf(content: bytes) -> str:
    """Extract text from all pages of a PDF byte blob."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text.strip())
    return "\n\n".join(pages)


def _load_text(content: bytes) -> str:
    """Decode raw bytes as UTF-8, replacing any undecodable bytes."""
    return content.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def ingest_file(
    content: bytes,
    filename: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[LCDocument]:
    """
    Load a file from raw bytes and split it into overlapping text chunks.

    Supports PDF and plain-text formats (txt, csv, md, …).  Chunk size and
    overlap default to the values in Settings but can be overridden per-call
    for testing or custom ingestion jobs.

    Args:
        content:        Raw file bytes (e.g. from ``await file.read()``).
        filename:       Original filename — used to detect the file type and
                        stored as ``source`` metadata on every chunk.
        chunk_size:     Override ``settings.CHUNK_SIZE`` for this call.
        chunk_overlap:  Override ``settings.CHUNK_OVERLAP`` for this call.

    Returns:
        A list of ``langchain_core.documents.Document`` objects, each
        carrying ``{"source": filename, "chunk_index": i}`` metadata.
    """
    suffix = Path(filename).suffix.lower()

    if suffix in _PDF_SUFFIXES:
        raw_text = _load_pdf(content)
    else:
        raw_text = _load_text(content)

    if not raw_text.strip():
        raise ValueError(f"No extractable text found in '{filename}'.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size or _settings.CHUNK_SIZE,
        chunk_overlap=chunk_overlap or _settings.CHUNK_OVERLAP,
        length_function=len,
        # Prefer splitting on paragraph breaks, then sentence boundaries.
        separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
    )

    chunks: list[LCDocument] = splitter.create_documents(
        texts=[raw_text],
        metadatas=[{"source": filename}],
    )

    # Annotate each chunk with its index so retrieval results are traceable.
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i

    return chunks


def chunk_count(content: bytes, filename: str) -> int:
    """Utility — return how many chunks a file would produce without storing."""
    return len(ingest_file(content, filename))
