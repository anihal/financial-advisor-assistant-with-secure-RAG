from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ElementType(str, Enum):
    """The kind of content a :class:`ParsedElement` carries.

    The distinction drives downstream chunking: ``TABLE`` elements are
    *atomic* — they are never split across the middle of a row, so the
    column headers always stay attached to their data — whereas ``TEXT``
    and ``HEADING`` flow together and are split on natural boundaries.
    """

    TEXT = "text"
    TABLE = "table"
    HEADING = "heading"


@dataclass
class ParsedElement:
    """A single structural unit extracted from a source document.

    Parsers return an ordered list of these.  Each element keeps its own
    provenance metadata (page number, sheet name, …) so the chunker can
    build accurate citations even when one physical file mixes prose and
    tables across many pages.

    Attributes:
        content:      The rendered text.  For ``TABLE`` elements this is a
                      GitHub-flavoured Markdown table so the row/column
                      structure survives into the embedding and the LLM
                      context window.
        element_type: One of :class:`ElementType`.
        metadata:     Free-form provenance, e.g. ``{"page_number": 3,
                      "total_pages": 40}`` or ``{"sheet": "Holdings"}``.
        atomic:       When ``True`` the chunker must not split this element
                      across the middle of a logical record.  Tables set
                      this so a chunk never loses its header row.
    """

    content: str
    element_type: ElementType = ElementType.TEXT
    metadata: dict = field(default_factory=dict)
    atomic: bool = False

    def is_empty(self) -> bool:
        return not self.content or not self.content.strip()


class UnsupportedFileTypeError(ValueError):
    """Raised when no registered parser can handle a file's extension."""


class ParserDependencyError(RuntimeError):
    """Raised when a parser's optional third-party dependency is missing.

    Carries an actionable message naming the pip package to install, so an
    operator hitting (say) an ``.xlsx`` upload without ``openpyxl`` gets a
    clear remedy instead of a bare ``ImportError`` deep in the stack.
    """
