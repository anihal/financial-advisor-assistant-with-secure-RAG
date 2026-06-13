from __future__ import annotations

import csv
import io
import logging

from app.rag.parsing.base import ElementType, ParsedElement, ParserDependencyError
from app.rag.parsing.tables import rows_to_markdown_chunks
from app.rag.parsing.text import decode_bytes

logger = logging.getLogger(__name__)

# Body rows per emitted table block.  Each block repeats the header, so a
# retrieved chunk of a long export is always self-describing.  50 rows of a
# typical holdings table fit comfortably inside the default 1,000-char chunk
# budget alongside the header.
_ROWS_PER_BLOCK = 50

# csv.Sniffer reads at most this many bytes to guess the delimiter.
_SNIFF_BYTES = 8192


def _detect_dialect(sample: str) -> type[csv.Dialect] | csv.Dialect:
    """Guess the delimiter (comma, semicolon, tab, …) from a text sample.

    European financial exports frequently use ``;`` because the comma is the
    decimal separator.  Sniffing avoids silently treating each line as one
    giant single-column cell.
    """
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        return csv.excel  # sensible comma-delimited default


def parse_csv(content: bytes, filename: str) -> list[ParsedElement]:
    """Parse a CSV/TSV into row-aware Markdown table elements.

    Unlike the old path (which decoded the bytes and handed them to a
    character splitter that could slice through the middle of a row), this
    keeps every record intact and repeats the header in each block, so the
    column meaning is never lost.
    """
    text = decode_bytes(content)
    if not text.strip():
        return []

    dialect = _detect_dialect(text[:_SNIFF_BYTES])
    rows = [row for row in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in row)]
    if not rows:
        return []

    blocks = rows_to_markdown_chunks(rows, max_rows=_ROWS_PER_BLOCK, has_header=True)
    return [
        ParsedElement(
            content=block,
            element_type=ElementType.TABLE,
            metadata={"row_block": i + 1},
            atomic=True,
        )
        for i, block in enumerate(blocks)
    ]


def parse_xlsx(content: bytes, filename: str) -> list[ParsedElement]:
    """Parse an Excel workbook into per-sheet, row-aware table elements.

    Each worksheet becomes one or more Markdown table blocks tagged with the
    sheet name, so a query can be traced back to "Holdings" vs "Cashflows".
    Requires the optional ``openpyxl`` dependency.
    """
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ParserDependencyError(
            "Parsing .xlsx files requires the 'openpyxl' package "
            "(pip install openpyxl)."
        ) from exc

    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    elements: list[ParsedElement] = []
    try:
        for sheet in workbook.worksheets:
            rows = [
                list(row)
                for row in sheet.iter_rows(values_only=True)
                if row is not None and any(c is not None and str(c).strip() for c in row)
            ]
            if not rows:
                continue
            blocks = rows_to_markdown_chunks(rows, max_rows=_ROWS_PER_BLOCK, has_header=True)
            for i, block in enumerate(blocks):
                content_md = f"Sheet: {sheet.title}\n\n{block}"
                elements.append(
                    ParsedElement(
                        content=content_md,
                        element_type=ElementType.TABLE,
                        metadata={"sheet": sheet.title, "row_block": i + 1},
                        atomic=True,
                    )
                )
    finally:
        workbook.close()
    return elements
