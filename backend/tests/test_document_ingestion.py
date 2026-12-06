"""Tests for app.services.documents.storage.

The error paths (no DB configured, not a PDF) are unit-testable without a
database. The full ingest-and-persist flow is a DB-reachability-gated
integration test, matching test_postgres_store.py's pattern — it is skipped
automatically if DATABASE_URL isn't set or Postgres isn't reachable.
"""

import os

import psycopg
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.documents.storage import DocumentsUnavailable, InvalidUpload, get_document_chunks, ingest_pdf, list_documents

DSN = os.environ.get("DATABASE_URL")


def _db_reachable() -> bool:
    if not DSN:
        return False
    try:
        with psycopg.connect(DSN, connect_timeout=2):
            return True
    except Exception:
        return False


def _sample_pdf_bytes(tmp_path, text="Hello DEALIQ document ingestion test."):
    path = tmp_path / "x.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawString(72, 750, text)
    c.showPage()
    c.save()
    return path.read_bytes()


# --------------------------------------------------------------------------
# Unit-testable error paths (no database required)
# --------------------------------------------------------------------------


def test_ingest_rejects_non_pdf_bytes():
    with pytest.raises(InvalidUpload, match="does not look like a PDF"):
        ingest_pdf(b"not a pdf at all", "fake.pdf")


@pytest.mark.skipif(_db_reachable(), reason="this test asserts the no-database error path specifically")
def test_ingest_without_database_raises_documents_unavailable(tmp_path):
    pdf_bytes = _sample_pdf_bytes(tmp_path)
    with pytest.raises(DocumentsUnavailable, match="configured Postgres database"):
        ingest_pdf(pdf_bytes, "sample.pdf")


@pytest.mark.skipif(_db_reachable(), reason="this test asserts the no-database error path specifically")
def test_list_documents_without_database_raises():
    with pytest.raises(DocumentsUnavailable):
        list_documents()


@pytest.mark.skipif(_db_reachable(), reason="this test asserts the no-database error path specifically")
def test_get_chunks_without_database_raises():
    with pytest.raises(DocumentsUnavailable):
        get_document_chunks("00000000-0000-0000-0000-000000000000")


# --------------------------------------------------------------------------
# Full ingest-and-persist flow (requires a real reachable Postgres)
# --------------------------------------------------------------------------


pytestmark_db = pytest.mark.skipif(not _db_reachable(), reason="DATABASE_URL not set or Postgres unreachable")


@pytestmark_db
def test_ingest_pdf_persists_document_and_chunks(tmp_path):
    pdf_bytes = _sample_pdf_bytes(tmp_path, text="Tata Consumer FY2024 revenue was Rs 15,206 crore.")
    result = ingest_pdf(pdf_bytes, "tcpl_test_upload.pdf")
    try:
        assert result.parse_status == "parsed"
        assert result.page_count == 1
        assert result.chunk_count >= 1

        chunks = get_document_chunks(result.document_id)
        assert len(chunks) == result.chunk_count
        assert any("15,206" in c["content"] for c in chunks)

        docs = list_documents()
        assert any(str(d["id"]) == result.document_id for d in docs)
    finally:
        with psycopg.connect(DSN) as conn:
            with conn.cursor() as cur:
                cur.execute("delete from document_chunks where document_id = %s", (result.document_id,))
                cur.execute("delete from documents where id = %s", (result.document_id,))
            conn.commit()


@pytestmark_db
def test_ingest_pdf_is_idempotent_on_duplicate_upload(tmp_path):
    pdf_bytes = _sample_pdf_bytes(tmp_path, text="Duplicate-upload idempotency test content.")
    first = ingest_pdf(pdf_bytes, "dup_test.pdf")
    try:
        second = ingest_pdf(pdf_bytes, "dup_test_again.pdf")
        assert second.document_id == first.document_id
        assert second.sha256 == first.sha256
    finally:
        with psycopg.connect(DSN) as conn:
            with conn.cursor() as cur:
                cur.execute("delete from document_chunks where document_id = %s", (first.document_id,))
                cur.execute("delete from documents where id = %s", (first.document_id,))
            conn.commit()


@pytestmark_db
def test_ingest_pdf_rejects_unknown_company_id(tmp_path):
    pdf_bytes = _sample_pdf_bytes(tmp_path)
    with pytest.raises(InvalidUpload, match="Unknown company_id"):
        ingest_pdf(pdf_bytes, "x.pdf", company_id="not-a-real-company")
