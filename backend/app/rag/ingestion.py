from __future__ import annotations

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document as LCDocument

from app.core.config import get_settings
from app.rag.parsing import ParsedElement, parse_document

_settings = get_settings()


# ---------------------------------------------------------------------------
# Provenance header
# ---------------------------------------------------------------------------

def _provenance_header(filename: str, metadata: dict) -> str:
    """Build the ``[Source: …]`` header prepended to every chunk's text.

    The format is kept byte-compatible with the regex in
    ``retriever._parse_header`` so retrieval can recover the source and page
    without a separate metadata column:

        [Source: report.pdf | Page 12 of 48]
        [Source: holdings.csv]
    """
    page = metadata.get("page_number")
    total = metadata.get("total_pages")
    if page is not None and total is not None:
        return f"[Source: {filename} | Page {page} of {total}]\n\n"
    return f"[Source: {filename}]\n\n"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def ingest_file(
    content: bytes,
    filename: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[LCDocument]:
    """Parse a file into provenance-tagged, embedding-ready text chunks.

    Parsing is delegated to :func:`app.rag.parsing.parse_document`, which
    returns structured elements (prose, headings, and Markdown tables) with
    per-element metadata.  This function turns those elements into chunks
    with two rules that the old "flatten everything then split" approach
    could not honour:

    * **Tables stay whole.** Elements flagged ``atomic`` (tables from PDFs,
      CSVs, spreadsheets, and Word docs) become their own chunks and are
      never split through the middle of a row, so a retrieved fragment never
      loses its column headers.  Large tables are pre-split into
      header-repeating blocks by the parsers.
    * **Prose is merged then split on natural boundaries.** Consecutive text
      elements from the same page are joined before splitting, so short
      paragraphs are not stranded as tiny standalone chunks.

    Every chunk's ``page_content`` is prefixed with a structured provenance
    header (see :func:`_provenance_header`) that survives into the vector
    store and the LLM context window.

    Args:
        content:        Raw file bytes (e.g. from ``await file.read()``).
        filename:       Original filename — selects the parser and is stored
                        as ``source`` on every chunk.
        chunk_size:     Override ``settings.CHUNK_SIZE`` for this call.
        chunk_overlap:  Override ``settings.CHUNK_OVERLAP`` for this call.

    Returns:
        A list of ``LCDocument`` chunks, each carrying at least
        ``{"source": filename, "chunk_index": i}`` plus any element metadata
        (``page_number``/``total_pages`` for PDFs, ``sheet`` for spreadsheets).

    Raises:
        ValueError:               The file yielded no extractable text.
        UnsupportedFileTypeError: No parser is registered for the extension.
        ParserDependencyError:    A required optional dependency is missing.
    """
    elements: list[ParsedElement] = parse_document(content, filename)
    if not elements:
        raise ValueError(f"No extractable text found in '{filename}'.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size or _settings.CHUNK_SIZE,
        chunk_overlap=chunk_overlap or _settings.CHUNK_OVERLAP,
        length_function=len,
        # Prefer paragraph breaks, then Markdown table rows / line breaks,
        # then sentence boundaries.
        separators=["\n\n", "\n", ". ", "! ", "? ", " ", ""],
    )

    chunks: list[LCDocument] = []
    text_group: list[str] = []
    group_meta: dict = {}

    def flush_group() -> None:
        """Split the buffered prose for the current page into chunks."""
        nonlocal text_group, group_meta
        if not text_group:
            return
        merged = LCDocument(
            page_content="\n\n".join(text_group),
            metadata={"source": filename, **group_meta},
        )
        chunks.extend(splitter.split_documents([merged]))
        text_group = []
        group_meta = {}

    for element in elements:
        if element.is_empty():
            continue

        if element.atomic:
            # Tables interrupt the prose flow and are emitted whole.
            flush_group()
            chunks.append(
                LCDocument(
                    page_content=element.content,
                    metadata={"source": filename, **element.metadata},
                )
            )
            continue

        # Buffer prose, flushing when the page changes so chunks never blend
        # text across page boundaries (keeps page citations accurate).
        page = element.metadata.get("page_number")
        if text_group and page != group_meta.get("page_number"):
            flush_group()
        if not text_group:
            group_meta = dict(element.metadata)
        text_group.append(element.content)

    flush_group()

    if not chunks:
        raise ValueError(f"File '{filename}' produced no chunks after parsing.")

    # ── Annotate: chunk index + provenance header ───────────────────────────
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i
        header = _provenance_header(filename, chunk.metadata)
        chunk.page_content = header + chunk.page_content

    return chunks


def chunk_count(content: bytes, filename: str) -> int:
    """Utility — return how many chunks a file would produce without storing."""
    return len(ingest_file(content, filename))
