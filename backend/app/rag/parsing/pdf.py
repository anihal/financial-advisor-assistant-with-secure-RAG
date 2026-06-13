from __future__ import annotations

import logging

import fitz  # PyMuPDF

from app.rag.parsing.base import ElementType, ParsedElement
from app.rag.parsing.cleaning import clean_page_text, detect_repeated_lines
from app.rag.parsing.tables import rows_to_markdown

logger = logging.getLogger(__name__)

# Below this many extracted characters a page is treated as "image-only"
# (a scan) and routed to the OCR fallback if it is available.
_OCR_TRIGGER_CHARS = 16

# Render scanned pages at 2× zoom (~144 DPI) — a good accuracy/speed trade
# for Tesseract on financial statements.
_OCR_ZOOM = 2.0


def _ocr_page(page: "fitz.Page") -> str:
    """OCR a single page image, or return ``""`` if OCR is unavailable.

    pytesseract + Pillow are optional dependencies; many deployments parse
    only born-digital PDFs and should not be forced to install Tesseract.
    We import lazily and degrade gracefully so a scanned page yields no text
    rather than crashing the whole upload.
    """
    try:
        import io

        import pytesseract
        from PIL import Image
    except ImportError:
        logger.warning(
            "Scanned PDF page detected but OCR is unavailable. Install "
            "'pytesseract' and 'Pillow' (and the Tesseract binary) to "
            "extract text from image-only pages."
        )
        return ""

    try:
        pix = page.get_pixmap(matrix=fitz.Matrix(_OCR_ZOOM, _OCR_ZOOM))
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        return pytesseract.image_to_string(image)
    except Exception:  # pragma: no cover - depends on system Tesseract
        logger.exception("OCR failed for a PDF page; skipping it.")
        return ""


def _extract_tables(page: "fitz.Page") -> list[list[list]]:
    """Return each detected table on the page as a list of rows.

    Uses PyMuPDF's geometry-based table finder (available since 1.23).  If
    the installed build lacks ``find_tables`` we simply return nothing and
    fall back to plain-text extraction, so the parser stays compatible with
    older PyMuPDF versions.
    """
    finder = getattr(page, "find_tables", None)
    if finder is None:
        return []
    try:
        result = finder()
    except Exception:
        logger.debug("Table detection failed on a page; continuing.", exc_info=True)
        return []

    tables: list[list[list]] = []
    for table in getattr(result, "tables", []):
        try:
            extracted = table.extract()
        except Exception:
            continue
        # Require at least a header + one data row to count as a real table.
        if extracted and len(extracted) >= 2:
            tables.append(extracted)
    return tables


def parse_pdf(content: bytes, filename: str) -> list[ParsedElement]:
    """Parse a PDF into ordered text and table elements with provenance.

    Per page we:

    1. Detect and extract tables as Markdown elements (atomic, so chunking
       never severs a row from its header).
    2. Extract the remaining prose in natural reading order.
    3. Fall back to OCR when a page yields almost no text (a scan).

    Boilerplate running headers/footers that repeat across the document are
    detected up front and stripped from every page, and each page's text is
    de-hyphenated and whitespace-normalised before being returned.
    """
    doc = fitz.open(stream=content, filetype="pdf")
    total = doc.page_count

    try:
        # First pass: collect raw page text so we can spot repeated furniture.
        raw_pages: list[str] = [page.get_text("text", sort=True) for page in doc]
        banned = detect_repeated_lines(raw_pages)

        elements: list[ParsedElement] = []
        for page_index, page in enumerate(doc):
            page_number = page_index + 1
            base_meta = {"page_number": page_number, "total_pages": total}

            # ── Tables first ────────────────────────────────────────────────
            for table_no, rows in enumerate(_extract_tables(page), start=1):
                markdown = rows_to_markdown(rows, has_header=True)
                if markdown:
                    elements.append(
                        ParsedElement(
                            content=markdown,
                            element_type=ElementType.TABLE,
                            metadata={**base_meta, "table_index": table_no},
                            atomic=True,
                        )
                    )

            # ── Prose ───────────────────────────────────────────────────────
            raw = raw_pages[page_index]
            if len(raw.strip()) < _OCR_TRIGGER_CHARS:
                raw = _ocr_page(page) or raw

            cleaned = clean_page_text(raw, banned_lines=banned)
            if cleaned.strip():
                elements.append(
                    ParsedElement(
                        content=cleaned,
                        element_type=ElementType.TEXT,
                        metadata=dict(base_meta),
                    )
                )

        return elements
    finally:
        doc.close()
