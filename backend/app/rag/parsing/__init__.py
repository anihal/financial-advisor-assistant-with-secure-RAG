"""Structure-aware document parsing.

This package turns raw uploaded bytes into an ordered list of
:class:`ParsedElement` objects — prose, headings, and Markdown tables — each
carrying provenance metadata.  Compared with the previous "extract every page
as flat text" approach it preserves table structure, recovers text from
scanned PDFs via OCR, parses Office and tabular formats, and detects file
encodings instead of corrupting them.

Public API:
    parse_document(content, filename) -> list[ParsedElement]
    SUPPORTED_SUFFIXES -> frozenset[str]
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from app.rag.parsing.base import (
    ElementType,
    ParsedElement,
    ParserDependencyError,
    UnsupportedFileTypeError,
)
from app.rag.parsing.docx import parse_docx
from app.rag.parsing.pdf import parse_pdf
from app.rag.parsing.tabular import parse_csv, parse_xlsx
from app.rag.parsing.text import parse_text

# Map of lowercase file suffix -> parser function.  Adding a new format is a
# one-line registration here plus a parser module.
_PARSERS: dict[str, Callable[[bytes, str], list[ParsedElement]]] = {
    ".pdf": parse_pdf,
    ".csv": parse_csv,
    ".tsv": parse_csv,
    ".xlsx": parse_xlsx,
    ".xlsm": parse_xlsx,
    ".docx": parse_docx,
    ".txt": parse_text,
    ".md": parse_text,
    ".markdown": parse_text,
    ".rst": parse_text,
    ".html": parse_text,
    ".htm": parse_text,
    ".json": parse_text,
    ".log": parse_text,
}

SUPPORTED_SUFFIXES = frozenset(_PARSERS)


def parse_document(content: bytes, filename: str) -> list[ParsedElement]:
    """Dispatch to the parser registered for ``filename``'s extension.

    Args:
        content:  Raw file bytes.
        filename: Original filename — only its extension is used to choose a
                  parser.

    Returns:
        Ordered list of :class:`ParsedElement`.

    Raises:
        UnsupportedFileTypeError: No parser is registered for the extension.
        ParserDependencyError:    A required optional dependency is missing.
    """
    suffix = Path(filename).suffix.lower()
    parser = _PARSERS.get(suffix)
    if parser is None:
        raise UnsupportedFileTypeError(
            f"No parser registered for '{suffix or filename}'. "
            f"Supported types: {sorted(SUPPORTED_SUFFIXES)}"
        )
    return parser(content, filename)


__all__ = [
    "parse_document",
    "SUPPORTED_SUFFIXES",
    "ParsedElement",
    "ElementType",
    "ParserDependencyError",
    "UnsupportedFileTypeError",
]
