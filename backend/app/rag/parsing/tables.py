from __future__ import annotations

from typing import Sequence

# A cell value of ``None`` (empty PDF/XLSX cell) renders as a blank.
Cell = object


def _fmt(value: Cell) -> str:
    """Render a single cell value as clean, pipe-safe Markdown text."""
    if value is None:
        return ""
    text = str(value).strip()
    # Escape the column delimiter and collapse newlines so the row stays on
    # one Markdown line.
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def rows_to_markdown(rows: Sequence[Sequence[Cell]], *, has_header: bool = True) -> str:
    """Render a 2-D grid of cells as a GitHub-flavoured Markdown table.

    Markdown is used deliberately: it keeps every value glued to its column
    header in a form both the embedding model and the LLM read natively, so
    a query like "what was the 2023 expense ratio" can match the right cell
    instead of a soup of numbers.  Ragged rows are padded to the widest row
    so the table stays well-formed.
    """
    grid = [list(r) for r in rows if any(_fmt(c) for c in r)]
    if not grid:
        return ""

    width = max(len(r) for r in grid)
    for r in grid:
        r.extend([None] * (width - len(r)))

    if has_header:
        header, body = grid[0], grid[1:]
    else:
        # Synthesise positional headers so the structure is still explicit.
        header = [f"Column {i + 1}" for i in range(width)]
        body = grid

    lines = [
        "| " + " | ".join(_fmt(c) for c in header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    lines += ["| " + " | ".join(_fmt(c) for c in row) + " |" for row in body]
    return "\n".join(lines)


def rows_to_markdown_chunks(
    rows: Sequence[Sequence[Cell]],
    *,
    max_rows: int,
    has_header: bool = True,
) -> list[str]:
    """Split a large table into Markdown blocks, repeating the header in each.

    Keeps every block self-describing: a chunk of a 5,000-row holdings export
    still carries the column names, so a retrieved fragment is never an
    anonymous block of numbers.  ``max_rows`` counts *body* rows per block.
    """
    grid = [list(r) for r in rows]
    if not grid:
        return []

    if has_header:
        header, body = grid[0], grid[1:]
    else:
        header, body = None, grid

    if not body:
        return [rows_to_markdown(grid, has_header=has_header)]

    blocks: list[str] = []
    for start in range(0, len(body), max_rows):
        window = body[start : start + max_rows]
        block_rows = ([header] + window) if header is not None else window
        rendered = rows_to_markdown(block_rows, has_header=header is not None)
        if rendered:
            blocks.append(rendered)
    return blocks
