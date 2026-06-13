from __future__ import annotations

import json
import logging

from app.rag.parsing.base import ElementType, ParsedElement
from app.rag.parsing.cleaning import normalize_whitespace

logger = logging.getLogger(__name__)

# Tried in order when no library-detected encoding is available.  utf-8-sig
# transparently strips a BOM; cp1252 / latin-1 cover the Windows exports that
# financial back-office systems still emit (with £, €, – characters).
_FALLBACK_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def decode_bytes(content: bytes) -> str:
    """Decode bytes to text, detecting the encoding instead of mangling it.

    The previous implementation hard-coded ``utf-8`` with
    ``errors="replace"``, which silently turned every non-UTF-8 byte into
    ``�`` — corrupting currency symbols and accented client names in
    Windows-encoded exports.  Here we try a real detector first (``chardet``
    if installed) and then a short ladder of common financial-export
    encodings, only falling back to lossy replacement as a last resort.
    """
    text: str | None = None

    try:
        import chardet

        guess = chardet.detect(content)
        encoding = guess.get("encoding")
        confidence = guess.get("confidence") or 0.0
        if encoding and confidence >= 0.6:
            try:
                text = content.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                text = None
    except ImportError:
        pass

    if text is None:
        for encoding in _FALLBACK_ENCODINGS:
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue

    if text is None:
        logger.warning("Falling back to lossy UTF-8 decode; some bytes were replaced.")
        text = content.decode("utf-8", errors="replace")

    # A detector may report plain "utf-8" for BOM-prefixed content, leaving a
    # stray U+FEFF at the start; strip it so it never pollutes a chunk.
    return text.lstrip("﻿")


def parse_text(content: bytes, filename: str) -> list[ParsedElement]:
    """Parse a plain-text / Markdown / HTML / JSON file into one text element.

    JSON is pretty-printed so its key/value structure is legible to the
    embedding model; everything else is decoded and whitespace-normalised.
    Structural splitting happens later in the chunker, which understands
    Markdown and prose boundaries.
    """
    text = decode_bytes(content)

    if filename.lower().endswith(".json"):
        try:
            text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
        except (json.JSONDecodeError, ValueError):
            # Not valid JSON despite the extension — keep the raw text.
            logger.debug("'%s' has a .json extension but is not valid JSON.", filename)

    cleaned = normalize_whitespace(text)
    if not cleaned.strip():
        return []
    return [ParsedElement(content=cleaned, element_type=ElementType.TEXT)]
