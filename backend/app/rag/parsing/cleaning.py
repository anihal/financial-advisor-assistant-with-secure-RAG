from __future__ import annotations

import re
from collections import Counter
from typing import Sequence

# ---------------------------------------------------------------------------
# Regexes (compiled once at import)
# ---------------------------------------------------------------------------

# A word split across a line break by hyphenation, e.g. "invest-\nment".
# We only join when a lowercase letter precedes the hyphen and a letter
# follows, so genuine hyphenated terms ("year-end") and numeric ranges
# ("10-15") that happen to wrap are left untouched.
_HYPHEN_LINEBREAK_RE = re.compile(r"(?<=[a-z])-\n(?=[a-z])")

# Three or more blank lines collapse to a single paragraph break.
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")

# Runs of spaces / tabs (but not newlines) collapse to one space.
_INLINE_WHITESPACE_RE = re.compile(r"[ \t\f\v]+")

# A standalone page-number line such as "12", "- 12 -", "Page 12 of 48".
_PAGE_NUMBER_LINE_RE = re.compile(
    r"^\s*(?:[-–—]\s*)?(?:page\s+)?\d+(?:\s+of\s+\d+)?\s*(?:[-–—])?\s*$",
    re.IGNORECASE,
)


def dehyphenate(text: str) -> str:
    """Re-join words broken across a line by end-of-line hyphenation.

    PDF text extraction faithfully reproduces the typesetter's soft hyphens,
    leaving fragments like ``"invest-\\nment"`` that pollute embeddings and
    break keyword matching.  This stitches them back into ``"investment"``.
    """
    return _HYPHEN_LINEBREAK_RE.sub("", text)


def normalize_whitespace(text: str) -> str:
    """Collapse redundant whitespace while preserving paragraph structure.

    Inline runs of spaces/tabs become a single space and trailing spaces are
    trimmed per line, but single newlines (line breaks) and double newlines
    (paragraph breaks) are kept so the splitter can still find boundaries.
    """
    lines = [_INLINE_WHITESPACE_RE.sub(" ", line).strip() for line in text.splitlines()]
    collapsed = "\n".join(lines)
    return _EXCESS_BLANK_LINES_RE.sub("\n\n", collapsed).strip()


def strip_page_number_lines(text: str) -> str:
    """Drop lines that consist solely of a page number / "Page x of y"."""
    kept = [ln for ln in text.splitlines() if not _PAGE_NUMBER_LINE_RE.match(ln)]
    return "\n".join(kept)


def detect_repeated_lines(
    pages: Sequence[str],
    *,
    min_pages: int = 3,
    threshold: float = 0.6,
) -> set[str]:
    """Identify running headers / footers that repeat across many pages.

    A line appearing (verbatim, trimmed) on at least ``threshold`` of the
    pages is almost certainly boilerplate — a running header, footer, or
    confidentiality notice — rather than content.  We only consider the
    first and last few lines of each page, where such furniture lives, to
    avoid stripping a sentence that legitimately recurs in the body.

    Returns the set of offending lines so the caller can remove them.  With
    fewer than ``min_pages`` pages there is not enough signal, so nothing is
    flagged.
    """
    if len(pages) < min_pages:
        return set()

    counts: Counter[str] = Counter()
    for page in pages:
        lines = [ln.strip() for ln in page.splitlines() if ln.strip()]
        # Only the top 3 and bottom 3 lines are candidate furniture.
        candidates = set(lines[:3] + lines[-3:])
        for line in candidates:
            # Ignore very short tokens and pure numbers — handled elsewhere.
            if len(line) >= 4 and not line.isdigit():
                counts[line] += 1

    cutoff = max(min_pages, int(len(pages) * threshold))
    return {line for line, n in counts.items() if n >= cutoff}


def remove_lines(text: str, banned: set[str]) -> str:
    """Remove every line whose trimmed form is in ``banned``."""
    if not banned:
        return text
    kept = [ln for ln in text.splitlines() if ln.strip() not in banned]
    return "\n".join(kept)


def clean_page_text(text: str, *, banned_lines: set[str] | None = None) -> str:
    """Apply the full cleanup pass to a single page of extracted PDF text.

    Order matters: de-hyphenate before whitespace normalisation (so the
    join sees the original ``-\\n``), strip boilerplate lines, then drop
    bare page-number lines, and finally normalise whitespace.
    """
    text = dehyphenate(text)
    if banned_lines:
        text = remove_lines(text, banned_lines)
    text = strip_page_number_lines(text)
    return normalize_whitespace(text)
