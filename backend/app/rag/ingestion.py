from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF — significantly better PDF parsing than pypdf for
             # complex financial layouts (tables, columns, footnotes, ligatures)
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document as LCDocument

from app.core.config import get_settings

_settings = get_settings()

_PDF_SUFFIXES  = {".pdf"}
_TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".html", ".rst"}


# ---------------------------------------------------------------------------
# Private loaders
# ---------------------------------------------------------------------------

def _load_pdf_pages(content: bytes, filename: str) -> list[LCDocument]:
    """
    Extract text from each page of a PDF as a separate ``LCDocument``.

    Why per-page extraction matters
    --------------------------------
    Extracting the whole PDF into one string first and then splitting loses
    all page boundaries.  Splitting *after* extraction means chunks can span
    multiple pages with no indication of where they came from.  By working
    page-by-page we preserve the ``page_number`` and ``total_pages`` fields
    in every chunk's metadata, which the splitter propagates automatically
    via ``split_documents``.

    Why PyMuPDF over pypdf
    -----------------------
    pypdf relies on a simple content-stream parser that struggles with:
    - Ligature / glyph substitutions common in typeset financial reports
    - Multi-column layouts (reads columns left-to-right across the page)
    - Compressed or XRef-rebuilt streams produced by some PDF writers

    PyMuPDF (libmupdf) is a mature C library used in production document
    pipelines; it handles all of the above and typically extracts 2-5× more
    usable text from dense financial PDFs.
    """
    doc = fitz.open(stream=content, filetype="pdf")
    total = len(doc)
    pages: list[LCDocument] = []

    for page_num in range(total):
        text = doc[page_num].get_text()
        if text.strip():
            pages.append(
                LCDocument(
                    page_content=text,
                    metadata={
                        "source":       filename,
                        "page_number":  page_num + 1,   # 1-based for human display
                        "total_pages":  total,
                    },
                )
            )

    doc.close()
    return pages


def _load_text(content: bytes, filename: str) -> list[LCDocument]:
    """Decode raw bytes as UTF-8 and wrap in a single LCDocument."""
    text = content.decode("utf-8", errors="replace")
    return [LCDocument(page_content=text, metadata={"source": filename})]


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

    Every chunk's ``page_content`` is prefixed with a structured header::

        [Source: report.pdf | Page 12 of 48]

    This header survives into the vector store and surfaces in the LLM's
    context window, so the model always knows the provenance of each passage
    without requiring a separate metadata column in the database.

    Args:
        content:        Raw file bytes (e.g. from ``await file.read()``).
        filename:       Original filename — used to detect the file type and
                        stored as ``source`` metadata on every chunk.
        chunk_size:     Override ``settings.CHUNK_SIZE`` for this call.
        chunk_overlap:  Override ``settings.CHUNK_OVERLAP`` for this call.

    Returns:
        A list of ``LCDocument`` objects each carrying at minimum::

            {"source": filename, "chunk_index": i}

        PDF chunks additionally carry ``page_number`` and ``total_pages``.
    """
    suffix = Path(filename).suffix.lower()

    # ── Load ─────────────────────────────────────────────────────────────────
    if suffix in _PDF_SUFFIXES:
        source_docs = _load_pdf_pages(content, filename)
    else:
        source_docs = _load_text(content, filename)

    if not source_docs:
        raise ValueError(f"No extractable text found in '{filename}'.")

    # ── Split ─────────────────────────────────────────────────────────────────
    # chunk_size=1000 / chunk_overlap=200 is the sweet spot for financial prose:
    # - 1000 chars ≈ 1–2 paragraphs; paragraphs are not cut in half
    # - 200-char overlap carries enough context for the LLM to bridge splits
    #   (e.g. a sentence that starts one chunk and ends another)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size or _settings.CHUNK_SIZE,
        chunk_overlap=chunk_overlap or _settings.CHUNK_OVERLAP,
        length_function=len,
        # Prefer splitting on paragraph breaks, then sentence boundaries.
        separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
    )

    # split_documents propagates every key from the source doc's metadata dict
    # (source, page_number, total_pages) into every child chunk automatically.
    chunks: list[LCDocument] = splitter.split_documents(source_docs)

    if not chunks:
        raise ValueError(f"File '{filename}' produced no chunks after splitting.")

    # ── Annotate ──────────────────────────────────────────────────────────────
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i

        # Build a provenance header and prepend it to the chunk text.
        # Because DocumentChunk has no metadata column, this is the only
        # mechanism that survives into the vector store and reaches the LLM.
        page_num   = chunk.metadata.get("page_number")
        total_pages = chunk.metadata.get("total_pages")

        if page_num is not None:
            header = f"[Source: {filename} | Page {page_num} of {total_pages}]\n\n"
        else:
            header = f"[Source: {filename}]\n\n"

        chunk.page_content = header + chunk.page_content

    return chunks


def chunk_count(content: bytes, filename: str) -> int:
    """Utility — return how many chunks a file would produce without storing."""
    return len(ingest_file(content, filename))
