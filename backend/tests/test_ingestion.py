"""Tests for chunking + provenance behaviour in app.rag.ingestion.

Verifies the two guarantees that the structure-aware rewrite adds:
tables survive chunking intact, and the provenance header stays compatible
with the regex the retriever uses to recover citations.
"""

from __future__ import annotations

import io

import pytest

from app.rag.ingestion import ingest_file
from app.rag.parsing import UnsupportedFileTypeError
from app.rag.retriever import _parse_header  # provenance contract under test


def test_every_chunk_has_compatible_provenance_header():
    csv_bytes = b"Asset,Value\nBonds,100\n"
    chunks = ingest_file(csv_bytes, "holdings.csv")
    assert chunks
    for chunk in chunks:
        meta = _parse_header(chunk.page_content)
        assert meta.get("source") == "holdings.csv"


def test_pdf_chunk_header_carries_page_numbers():
    import fitz

    doc = fitz.open()
    for i in range(2):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1} body text about portfolios.", fontsize=11)
    pdf = doc.tobytes()
    doc.close()

    chunks = ingest_file(pdf, "report.pdf")
    parsed = [_parse_header(c.page_content) for c in chunks]
    assert any(m.get("page_number") == 1 and m.get("total_pages") == 2 for m in parsed)


def test_table_chunk_kept_whole_with_header():
    # A CSV small enough to fit one block must remain a single intact chunk.
    csv_bytes = b"Asset,Value\nBonds,100\nEquities,250\n"
    chunks = ingest_file(csv_bytes, "holdings.csv")
    assert len(chunks) == 1
    body = chunks[0].page_content
    # Header row and both data rows present in the same chunk.
    assert "| Asset | Value |" in body
    assert "Bonds" in body and "Equities" in body


def test_chunks_have_sequential_indices():
    rows = ["Ticker,Shares"] + [f"T{i},{i}" for i in range(200)]
    csv_bytes = ("\n".join(rows)).encode("utf-8")
    chunks = ingest_file(csv_bytes, "big.csv")
    indices = [c.metadata["chunk_index"] for c in chunks]
    assert indices == list(range(len(chunks)))


def test_xlsx_chunk_records_sheet_metadata():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Cashflows"
    ws.append(["Date", "Amount"])
    ws.append(["2026-01-01", 500])
    buf = io.BytesIO()
    wb.save(buf)

    chunks = ingest_file(buf.getvalue(), "book.xlsx")
    assert chunks
    assert chunks[0].metadata.get("sheet") == "Cashflows"
    assert "Sheet: Cashflows" in chunks[0].page_content


def test_empty_file_raises_value_error():
    with pytest.raises(ValueError):
        ingest_file(b"   \n  ", "empty.txt")


def test_unsupported_type_raises():
    with pytest.raises(UnsupportedFileTypeError):
        ingest_file(b"data", "thing.zip")
