"""Tests for the structure-aware document parsing system.

Run with::

    cd backend && python -m pytest tests/test_parsing.py -q
"""

from __future__ import annotations

import io

import fitz  # PyMuPDF
import pytest

from app.rag.parsing import (
    ElementType,
    SUPPORTED_SUFFIXES,
    UnsupportedFileTypeError,
    parse_document,
)
from app.rag.parsing.cleaning import (
    clean_page_text,
    dehyphenate,
    detect_repeated_lines,
    normalize_whitespace,
    strip_page_number_lines,
)
from app.rag.parsing.tables import rows_to_markdown, rows_to_markdown_chunks
from app.rag.parsing.text import decode_bytes


# ---------------------------------------------------------------------------
# cleaning
# ---------------------------------------------------------------------------

def test_dehyphenate_joins_wrapped_words():
    assert dehyphenate("invest-\nment") == "investment"


def test_dehyphenate_leaves_genuine_hyphens():
    # No newline → untouched; numeric ranges → untouched.
    assert dehyphenate("year-end") == "year-end"
    assert dehyphenate("10-\n15") == "10-\n15"


def test_normalize_whitespace_collapses_runs_but_keeps_paragraphs():
    text = "a    b\t c\n\n\n\nnext"
    assert normalize_whitespace(text) == "a b c\n\nnext"


def test_strip_page_number_lines():
    text = "Real content\n- 12 -\nPage 3 of 40\nMore content"
    assert strip_page_number_lines(text) == "Real content\nMore content"


def test_detect_repeated_lines_flags_running_headers():
    pages = [
        "CONFIDENTIAL\nbody one\nfooter x",
        "CONFIDENTIAL\nbody two\nfooter x",
        "CONFIDENTIAL\nbody three\nfooter x",
    ]
    banned = detect_repeated_lines(pages)
    assert "CONFIDENTIAL" in banned
    assert "footer x" in banned
    assert "body one" not in banned


def test_detect_repeated_lines_needs_minimum_pages():
    assert detect_repeated_lines(["a\nb"]) == set()


def test_clean_page_text_end_to_end():
    raw = "CONFIDENTIAL\nThe port-\nfolio grew.\n- 5 -"
    out = clean_page_text(raw, banned_lines={"CONFIDENTIAL"})
    assert "portfolio grew" in out
    assert "CONFIDENTIAL" not in out
    assert "- 5 -" not in out


# ---------------------------------------------------------------------------
# tables
# ---------------------------------------------------------------------------

def test_rows_to_markdown_basic():
    md = rows_to_markdown([["Asset", "Value"], ["Bonds", "100"]])
    lines = md.splitlines()
    assert lines[0] == "| Asset | Value |"
    assert lines[1] == "| --- | --- |"
    assert lines[2] == "| Bonds | 100 |"


def test_rows_to_markdown_escapes_pipes_and_pads_ragged_rows():
    md = rows_to_markdown([["A", "B"], ["x|y"]])
    assert "x\\|y" in md
    # Ragged row padded to width 2 → trailing empty cell.
    assert md.splitlines()[-1] == "| x\\|y |  |"


def test_rows_to_markdown_chunks_repeats_header():
    rows = [["H1", "H2"]] + [[str(i), str(i * 2)] for i in range(5)]
    blocks = rows_to_markdown_chunks(rows, max_rows=2, has_header=True)
    assert len(blocks) == 3  # 5 body rows / 2 per block
    for block in blocks:
        assert block.splitlines()[0] == "| H1 | H2 |"


# ---------------------------------------------------------------------------
# text decoding
# ---------------------------------------------------------------------------

def test_decode_bytes_handles_utf8():
    assert decode_bytes("café".encode("utf-8")) == "café"


def test_decode_bytes_handles_windows_1252_currency():
    # cp1252 pound sign would become � under the old errors="replace" path.
    assert "£" in decode_bytes("£100".encode("cp1252"))


def test_decode_bytes_strips_bom():
    assert decode_bytes("﻿hello".encode("utf-8-sig")) == "hello"


# ---------------------------------------------------------------------------
# dispatch
# ---------------------------------------------------------------------------

def test_unsupported_extension_raises():
    with pytest.raises(UnsupportedFileTypeError):
        parse_document(b"data", "archive.zip")


def test_supported_suffixes_include_office_formats():
    assert {".pdf", ".csv", ".xlsx", ".docx", ".txt"} <= SUPPORTED_SUFFIXES


# ---------------------------------------------------------------------------
# text parser
# ---------------------------------------------------------------------------

def test_parse_text_file():
    elements = parse_document(b"Hello world.\n\nSecond paragraph.", "note.txt")
    assert len(elements) == 1
    assert elements[0].element_type == ElementType.TEXT
    assert "Second paragraph" in elements[0].content


def test_parse_json_is_pretty_printed():
    elements = parse_document(b'{"b":2,"a":1}', "data.json")
    assert '"b": 2' in elements[0].content


# ---------------------------------------------------------------------------
# csv parser
# ---------------------------------------------------------------------------

def test_parse_csv_produces_atomic_table():
    csv_bytes = b"Asset,Value\nBonds,100\nEquities,250\n"
    elements = parse_document(csv_bytes, "holdings.csv")
    assert len(elements) == 1
    el = elements[0]
    assert el.element_type == ElementType.TABLE
    assert el.atomic is True
    assert "| Asset | Value |" in el.content
    assert "Equities" in el.content


def test_parse_csv_detects_semicolon_delimiter():
    csv_bytes = "Asset;Value\nBonds;1.000,50\n".encode("utf-8")
    elements = parse_document(csv_bytes, "eu.csv")
    # Sniffer should pick ';', yielding a 2-column table (not one big cell).
    header = elements[0].content.splitlines()[0]
    assert header == "| Asset | Value |"


def test_parse_csv_large_repeats_header_across_blocks():
    rows = ["Ticker,Shares"] + [f"T{i},{i}" for i in range(120)]
    csv_bytes = ("\n".join(rows)).encode("utf-8")
    elements = parse_document(csv_bytes, "big.csv")
    assert len(elements) >= 2
    for el in elements:
        assert el.content.splitlines()[0] == "| Ticker | Shares |"


# ---------------------------------------------------------------------------
# xlsx parser
# ---------------------------------------------------------------------------

def test_parse_xlsx_per_sheet():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Holdings"
    ws.append(["Asset", "Value"])
    ws.append(["Bonds", 100])
    buf = io.BytesIO()
    wb.save(buf)

    elements = parse_document(buf.getvalue(), "portfolio.xlsx")
    assert len(elements) == 1
    el = elements[0]
    assert el.element_type == ElementType.TABLE
    assert el.metadata["sheet"] == "Holdings"
    assert "Sheet: Holdings" in el.content
    assert "| Asset | Value |" in el.content


# ---------------------------------------------------------------------------
# docx parser
# ---------------------------------------------------------------------------

def test_parse_docx_text_and_table():
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_heading("Portfolio Summary", level=1)
    doc.add_paragraph("The portfolio performed well this quarter.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Asset"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Bonds"
    table.cell(1, 1).text = "100"
    buf = io.BytesIO()
    doc.save(buf)

    elements = parse_document(buf.getvalue(), "summary.docx")
    types = [e.element_type for e in elements]
    assert ElementType.HEADING in types
    assert ElementType.TEXT in types
    assert ElementType.TABLE in types
    table_el = next(e for e in elements if e.element_type == ElementType.TABLE)
    assert table_el.atomic is True
    assert "| Asset | Value |" in table_el.content


# ---------------------------------------------------------------------------
# pdf parser
# ---------------------------------------------------------------------------

def _make_pdf(pages_text: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_parse_pdf_extracts_text_with_page_metadata():
    pdf = _make_pdf(["First page content.", "Second page content."])
    elements = parse_document(pdf, "report.pdf")
    text_elements = [e for e in elements if e.element_type == ElementType.TEXT]
    assert len(text_elements) == 2
    assert text_elements[0].metadata["page_number"] == 1
    assert text_elements[0].metadata["total_pages"] == 2
    assert "First page content" in text_elements[0].content


def test_parse_pdf_strips_repeated_headers():
    pages = [f"CONFIDENTIAL REPORT\nUnique body number {i}." for i in range(4)]
    pdf = _make_pdf(pages)
    elements = parse_document(pdf, "multi.pdf")
    combined = "\n".join(e.content for e in elements)
    assert "CONFIDENTIAL REPORT" not in combined
    assert "Unique body number 0" in combined
