from __future__ import annotations

import io

from app.rag.parsing.base import ElementType, ParsedElement, ParserDependencyError
from app.rag.parsing.cleaning import normalize_whitespace
from app.rag.parsing.tables import rows_to_markdown

# Word style names that denote a heading; surfaced as HEADING elements so the
# document's section structure is preserved for retrieval.
_HEADING_PREFIX = "heading"


def parse_docx(content: bytes, filename: str) -> list[ParsedElement]:
    """Parse a Word ``.docx`` file into ordered text, heading, and table elements.

    Paragraphs and tables are emitted in document order so the narrative and
    its supporting tables stay adjacent.  Tables are rendered as Markdown and
    marked atomic.  Requires the optional ``python-docx`` dependency.
    """
    try:
        from docx import Document as DocxDocument
        from docx.document import Document as _DocumentClass
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:
        raise ParserDependencyError(
            "Parsing .docx files requires the 'python-docx' package "
            "(pip install python-docx)."
        ) from exc

    document = DocxDocument(io.BytesIO(content))
    body = document.element.body

    elements: list[ParsedElement] = []
    text_buffer: list[str] = []

    def flush_text() -> None:
        if text_buffer:
            joined = normalize_whitespace("\n\n".join(text_buffer))
            if joined.strip():
                elements.append(
                    ParsedElement(content=joined, element_type=ElementType.TEXT)
                )
            text_buffer.clear()

    # Walk the body in document order, distinguishing paragraphs from tables
    # by element tag (python-docx exposes no single ordered iterator).
    for child in body.iterchildren():
        if child.tag.endswith("}p"):
            para = Paragraph(child, document)
            text = para.text.strip()
            if not text:
                continue
            if (para.style and para.style.name or "").lower().startswith(_HEADING_PREFIX):
                flush_text()
                elements.append(
                    ParsedElement(content=text, element_type=ElementType.HEADING)
                )
            else:
                text_buffer.append(text)
        elif child.tag.endswith("}tbl"):
            flush_text()
            table = Table(child, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            markdown = rows_to_markdown(rows, has_header=True)
            if markdown:
                elements.append(
                    ParsedElement(
                        content=markdown,
                        element_type=ElementType.TABLE,
                        atomic=True,
                    )
                )

    flush_text()
    return elements
