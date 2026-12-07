"""Populate document_chunks.embedding for chunks that don't have one yet.

Separate from storage.py's ingest_pdf() on purpose: parsing/chunking a PDF
must succeed or fail on its own, before any embedding API call is made, so a
Gemini outage or quota error never looks like a parse failure (or vice
versa). A chunk with parse_status='parsed' and embedding IS NULL is a
perfectly valid, inspectable state — "parsed, not yet embedded" — not an
error.
"""

from __future__ import annotations

from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row

from app.core.config import get_settings
from app.services.documents.storage import DocumentsUnavailable
from app.services.embeddings.gemini import embed_texts

# Gemini's embed_content accepts a batch; keep batches modest so one failed
# call doesn't waste embeddings for a huge number of chunks, and so a single
# request stays well under any payload-size limit.
DEFAULT_BATCH_SIZE = 32


@dataclass(frozen=True)
class EmbeddingRunResult:
    document_id: str
    chunks_embedded: int
    chunks_already_embedded: int


def _require_dsn() -> str:
    settings = get_settings()
    if not settings.database_configured:
        raise DocumentsUnavailable(
            "Embedding needs a configured Postgres database (DATABASE_URL) — "
            "document_chunks only exists there."
        )
    return settings.database_url.get_secret_value()


def _vector_literal(values: list[float]) -> str:
    """Format a Python float list as a pgvector input literal, e.g. '[0.1,0.2,...]'."""
    return "[" + ",".join(repr(v) for v in values) + "]"


def embed_document_chunks(document_id: str, batch_size: int = DEFAULT_BATCH_SIZE) -> EmbeddingRunResult:
    """Embed every chunk of `document_id` that doesn't have an embedding yet.
    Idempotent: chunks that already have an embedding are left untouched and
    counted separately, so re-running this after a partial failure only
    pays for the chunks still missing one.
    """
    dsn = _require_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select count(*) as n from document_chunks where document_id = %s and embedding is not null",
                (document_id,),
            )
            already = cur.fetchone()["n"]

            cur.execute(
                "select id, content from document_chunks where document_id = %s and embedding is null order by page_number, chunk_index",
                (document_id,),
            )
            pending = cur.fetchall()

            embedded_count = 0
            for i in range(0, len(pending), batch_size):
                batch = pending[i : i + batch_size]
                vectors = embed_texts([row["content"] for row in batch])
                for row, vector in zip(batch, vectors):
                    cur.execute(
                        "update document_chunks set embedding = %s::vector where id = %s",
                        (_vector_literal(vector), row["id"]),
                    )
                conn.commit()
                embedded_count += len(batch)

            return EmbeddingRunResult(
                document_id=document_id,
                chunks_embedded=embedded_count,
                chunks_already_embedded=already,
            )
