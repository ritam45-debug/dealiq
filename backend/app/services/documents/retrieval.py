"""pgvector cosine-similarity retrieval over document_chunks.

This is RAG's "R" only — retrieval. It does not call an LLM to generate an
answer (that's the Company Intelligence agent, Phase 4's next task); it just
embeds a query and returns the nearest chunks with their page numbers, so
any answer built on top of this always has a real page to cite.
"""

from __future__ import annotations

from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row

from app.core.config import get_settings
from app.services.documents.storage import DocumentsUnavailable
from app.services.embeddings.gemini import embed_texts


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: str
    file_name: str
    page_number: int
    chunk_index: int
    content: str
    similarity: float  # cosine similarity, 1.0 = identical direction, higher is more similar


def _require_dsn() -> str:
    settings = get_settings()
    if not settings.database_configured:
        raise DocumentsUnavailable(
            "Retrieval needs a configured Postgres database (DATABASE_URL) — "
            "document_chunks only exists there."
        )
    return settings.database_url.get_secret_value()


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(repr(v) for v in values) + "]"


def search_similar_chunks(
    query_text: str,
    top_k: int = 5,
    document_id: str | None = None,
    company_id: str | None = None,
) -> list[RetrievedChunk]:
    """Embed `query_text` and return the top_k most similar chunks (by cosine
    similarity against pgvector's hnsw index), optionally restricted to one
    document or one company's documents.

    Chunks with no embedding yet are excluded by the `is not null` filter —
    they simply aren't candidates until embed_document_chunks() has run on
    their document, never surfaced with a fabricated or zero similarity score.
    """
    if top_k <= 0:
        raise ValueError("top_k must be positive")
    if not query_text.strip():
        raise ValueError("query_text cannot be empty")

    dsn = _require_dsn()
    [query_vector] = embed_texts([query_text])
    vector_literal = _vector_literal(query_vector)

    where_clauses = ["dc.embedding is not null"]
    params: list = []
    if document_id is not None:
        where_clauses.append("dc.document_id = %s")
        params.append(document_id)
    if company_id is not None:
        where_clauses.append("d.company_id = %s")
        params.append(company_id)
    where_sql = " and ".join(where_clauses)

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                select d.id as document_id, d.file_name, dc.page_number, dc.chunk_index, dc.content,
                       1 - (dc.embedding <=> %s::vector) as similarity
                from document_chunks dc
                join documents d on d.id = dc.document_id
                where {where_sql}
                order by dc.embedding <=> %s::vector
                limit %s
                """,
                [vector_literal, *params, vector_literal, top_k],
            )
            rows = cur.fetchall()

    return [
        RetrievedChunk(
            document_id=str(row["document_id"]),
            file_name=row["file_name"],
            page_number=row["page_number"],
            chunk_index=row["chunk_index"],
            content=row["content"],
            similarity=float(row["similarity"]),
        )
        for row in rows
    ]
