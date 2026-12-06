"""Document ingestion: upload -> store -> parse -> chunk -> persist.

This is Postgres-only. `documents` and `document_chunks` (supabase/migrations/
0001_initial_schema.sql) don't exist in the read-only seed store, and there is
no seed-mode equivalent — unlike financial observations, an uploaded PDF has
no meaningful "hand-sourced JSON" stand-in. Calling this without DATABASE_URL
configured raises DocumentsUnavailable rather than silently pretending to
store the file.

File bytes are currently saved to local disk under `backend/data/uploads/`,
keyed by their sha256, rather than to Supabase Storage — the `storage_path`
column exists for a real bucket path, but wiring actual Supabase Storage
upload is not done in this phase. This is called out explicitly rather than
implied by the column name: `storage_path` here is a local filesystem path,
not yet a signed Supabase Storage URL.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.core.config import get_settings
from app.services.documents.parsing import PdfParseError, chunk_pages, extract_pages, sha256_of_file

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "data" / "uploads"


class DocumentsUnavailable(RuntimeError):
    """Raised when document ingestion is attempted without a configured database."""


class InvalidUpload(ValueError):
    """Raised for a file that isn't actually a PDF, or references an unknown company/deal/source."""


@dataclass(frozen=True)
class IngestResult:
    document_id: str
    file_name: str
    page_count: int
    chunk_count: int
    parse_status: str
    sha256: str


def _require_dsn() -> str:
    settings = get_settings()
    if not settings.database_configured:
        raise DocumentsUnavailable(
            "Document ingestion needs a configured Postgres database (DATABASE_URL). "
            "The read-only seed store has no document storage — see "
            "docs/ARCHITECTURE.md and app/services/documents/storage.py."
        )
    return settings.database_url.get_secret_value()


def ingest_pdf(
    file_bytes: bytes,
    file_name: str,
    company_id: str | None = None,
    deal_id: str | None = None,
    source_id: str | None = None,
) -> IngestResult:
    """Save, parse and chunk a PDF upload, persisting `documents` and
    `document_chunks` rows. Embeddings are left null here — populating them
    is a separate step (Phase 4, task: embeddings + pgvector RAG retrieval)
    so a parse failure never needs an API call to have happened first.
    """
    if not file_bytes.startswith(b"%PDF-"):
        raise InvalidUpload(f"'{file_name}' does not look like a PDF (missing %PDF header)")

    dsn = _require_dsn()

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    document_id = str(uuid.uuid4())
    sha256 = __import__("hashlib").sha256(file_bytes).hexdigest()
    storage_path = str(UPLOAD_DIR / f"{sha256}.pdf")
    Path(storage_path).write_bytes(file_bytes)

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            if company_id is not None:
                cur.execute("select 1 from companies where id = %s", (company_id,))
                if cur.fetchone() is None:
                    raise InvalidUpload(f"Unknown company_id '{company_id}'")
            if deal_id is not None:
                cur.execute("select 1 from deals where id = %s", (deal_id,))
                if cur.fetchone() is None:
                    raise InvalidUpload(f"Unknown deal_id '{deal_id}'")
            if source_id is not None:
                cur.execute("select 1 from sources where id = %s", (source_id,))
                if cur.fetchone() is None:
                    raise InvalidUpload(f"Unknown source_id '{source_id}'")

            cur.execute("select id from documents where sha256 = %s", (sha256,))
            existing = cur.fetchone()
            if existing is not None:
                document_id = existing["id"]
                cur.execute("select count(*) as n from document_chunks where document_id = %s", (document_id,))
                chunk_count = cur.fetchone()["n"]
                cur.execute("select page_count, parse_status from documents where id = %s", (document_id,))
                row = cur.fetchone()
                return IngestResult(
                    document_id=str(document_id),
                    file_name=file_name,
                    page_count=row["page_count"] or 0,
                    chunk_count=chunk_count,
                    parse_status=row["parse_status"],
                    sha256=sha256,
                )

            cur.execute(
                """
                insert into documents (id, company_id, deal_id, source_id, file_name, storage_path, mime_type, sha256, parse_status)
                values (%s, %s, %s, %s, %s, %s, 'application/pdf', %s, 'pending')
                """,
                (document_id, company_id, deal_id, source_id, file_name, storage_path, sha256),
            )
            conn.commit()

            try:
                pages = extract_pages(storage_path)
                chunks = chunk_pages(pages)
            except PdfParseError as e:
                cur.execute("update documents set parse_status = 'failed' where id = %s", (document_id,))
                conn.commit()
                raise

            cur.executemany(
                """
                insert into document_chunks (document_id, page_number, chunk_index, content)
                values (%s, %s, %s, %s)
                """,
                [(document_id, c.page_number, c.chunk_index, c.content) for c in chunks],
            )
            cur.execute(
                "update documents set page_count = %s, parse_status = 'parsed' where id = %s",
                (len(pages), document_id),
            )
            conn.commit()

            return IngestResult(
                document_id=document_id,
                file_name=file_name,
                page_count=len(pages),
                chunk_count=len(chunks),
                parse_status="parsed",
                sha256=sha256,
            )


def list_documents() -> list[dict]:
    dsn = _require_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, company_id, deal_id, file_name, page_count, parse_status, uploaded_at from documents order by uploaded_at desc"
            )
            return [dict(row) for row in cur.fetchall()]


def get_document_chunks(document_id: str) -> list[dict]:
    dsn = _require_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select page_number, chunk_index, content from document_chunks where document_id = %s order by page_number, chunk_index",
                (document_id,),
            )
            return [dict(row) for row in cur.fetchall()]
