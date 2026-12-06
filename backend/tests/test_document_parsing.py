"""Tests for app.services.documents.parsing.

Builds a real, small PDF fixture with reportlab (not a mock) so extract_pages
is exercised against actual PDF bytes, not a stubbed-out parser.
"""

import hashlib

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.documents.parsing import (
    Chunk,
    PageText,
    PdfParseError,
    chunk_pages,
    chunk_text,
    extract_pages,
    sha256_of_file,
)


@pytest.fixture
def sample_pdf(tmp_path):
    path = tmp_path / "sample.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawString(72, 750, "Page one: Tata Consumer Products FY2024 results.")
    c.drawString(72, 730, "Revenue from operations was Rs 15,206 crore, up 10 percent.")
    c.showPage()
    c.drawString(72, 750, "Page two: EBITDA was Rs 2,323 crore, up 24 percent.")
    c.showPage()
    c.save()
    return path


@pytest.fixture
def empty_pdf(tmp_path):
    path = tmp_path / "empty.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.showPage()
    c.save()
    return path


# --------------------------------------------------------------------------
# extract_pages
# --------------------------------------------------------------------------


def test_extract_pages_returns_one_entry_per_page(sample_pdf):
    pages = extract_pages(sample_pdf)
    assert len(pages) == 2
    assert all(isinstance(p, PageText) for p in pages)


def test_extract_pages_is_one_indexed(sample_pdf):
    pages = extract_pages(sample_pdf)
    assert [p.page_number for p in pages] == [1, 2]


def test_extract_pages_captures_real_text(sample_pdf):
    pages = extract_pages(sample_pdf)
    assert "15,206" in pages[0].text
    assert "2,323" in pages[1].text


def test_extract_pages_missing_file_raises():
    with pytest.raises(PdfParseError, match="not found"):
        extract_pages("/tmp/does-not-exist-dealiq-test.pdf")


def test_extract_pages_rejects_corrupt_file(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not actually a pdf")
    with pytest.raises(PdfParseError):
        extract_pages(bad)


# --------------------------------------------------------------------------
# sha256_of_file
# --------------------------------------------------------------------------


def test_sha256_of_file_matches_manual_hash(sample_pdf):
    expected = hashlib.sha256(sample_pdf.read_bytes()).hexdigest()
    assert sha256_of_file(sample_pdf) == expected


def test_sha256_of_file_is_deterministic(sample_pdf):
    assert sha256_of_file(sample_pdf) == sha256_of_file(sample_pdf)


# --------------------------------------------------------------------------
# chunk_text
# --------------------------------------------------------------------------


def test_chunk_text_short_text_single_chunk():
    chunks = chunk_text("A short page of text.", page_number=1)
    assert len(chunks) == 1
    assert chunks[0] == Chunk(page_number=1, chunk_index=0, content="A short page of text.")


def test_chunk_text_empty_text_returns_no_chunks():
    assert chunk_text("   ", page_number=1) == []
    assert chunk_text("", page_number=1) == []


def test_chunk_text_splits_long_text_into_multiple_chunks():
    long_text = ("Sentence number {n}. " * 500).format(n="x")
    # Build genuinely distinct sentences so paragraph-boundary splitting has real content to work with.
    long_text = " ".join(f"Sentence number {i}." for i in range(500))
    chunks = chunk_text(long_text, page_number=3, chunk_chars=200, overlap_chars=20)
    assert len(chunks) > 1
    assert all(c.page_number == 3 for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_chunk_text_rejects_nonpositive_chunk_chars():
    with pytest.raises(ValueError):
        chunk_text("hello", page_number=1, chunk_chars=0)


def test_chunk_text_rejects_overlap_too_large():
    with pytest.raises(ValueError):
        chunk_text("hello world", page_number=1, chunk_chars=10, overlap_chars=10)


def test_chunk_text_start_index_offsets_chunk_index():
    long_text = " ".join(f"Sentence {i}." for i in range(200))
    chunks = chunk_text(long_text, page_number=1, chunk_chars=100, overlap_chars=10, start_index=5)
    assert chunks[0].chunk_index == 5
    assert [c.chunk_index for c in chunks] == list(range(5, 5 + len(chunks)))


def test_chunk_text_makes_forward_progress_on_pathological_input():
    # A single "paragraph" with no sentence/paragraph breaks at all must still terminate.
    pathological = "x" * 10_000
    chunks = chunk_text(pathological, page_number=1, chunk_chars=100, overlap_chars=50)
    assert len(chunks) > 1
    assert "".join(c.content[:1] for c in chunks)  # just proving it actually returned content, not hanging


# --------------------------------------------------------------------------
# chunk_pages (document-level, real PDF)
# --------------------------------------------------------------------------


def test_chunk_pages_from_real_pdf(sample_pdf):
    pages = extract_pages(sample_pdf)
    chunks = chunk_pages(pages)
    assert len(chunks) >= 2  # at least one chunk per non-empty page
    assert {c.page_number for c in chunks} == {1, 2}
    # Each page's own chunk_index starts at 0 (DB constraint is unique per page, not per document)
    page_1_chunks = [c for c in chunks if c.page_number == 1]
    assert page_1_chunks[0].chunk_index == 0


def test_chunk_pages_empty_page_produces_no_chunks(empty_pdf):
    pages = extract_pages(empty_pdf)
    chunks = chunk_pages(pages)
    assert chunks == []
