"""DB-reachability-gated tests for the embedding pipeline and pgvector
retrieval (app.services.documents.embedding_pipeline / retrieval).

These mock embed_texts() so the SQL (vector literal formatting, the
hnsw/cosine-distance query, the join back to documents) is verified against
a real Postgres + pgvector, independent of whether Gemini itself is
reachable from this sandbox (it isn't — see test_embeddings_gemini.py).
A live-Gemini + live-Postgres end-to-end test is a separate, explicit
concern that only matters outside this sandbox.
"""

import os
from unittest.mock import patch

import psycopg
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.documents.embedding_pipeline import embed_document_chunks
from app.services.documents.retrieval import search_similar_chunks
from app.services.documents.storage import ingest_pdf

DSN = os.environ.get("DATABASE_URL")


def _db_reachable() -> bool:
    if not DSN:
        return False
    try:
        with psycopg.connect(DSN, connect_timeout=2):
            return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_reachable(), reason="DATABASE_URL not set or Postgres unreachable")


def _fake_vector(seed: float, dim: int = 768) -> list[float]:
    # A deterministic, distinguishable fake embedding — not random, so two
    # calls with the same seed always produce comparable vectors in tests.
    return [seed] * dim


def _sample_pdf_bytes(tmp_path, text: str) -> bytes:
    path = tmp_path / "x.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawString(72, 750, text)
    c.showPage()
    c.save()
    return path.read_bytes()


@pytest.fixture
def ingested_document(tmp_path):
    pdf_bytes = _sample_pdf_bytes(tmp_path, "Tata Consumer Products FY2024 EBITDA margin expanded significantly.")
    result = ingest_pdf(pdf_bytes, "retrieval_test.pdf")
    yield result
    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute("delete from document_chunks where document_id = %s", (result.document_id,))
            cur.execute("delete from documents where id = %s", (result.document_id,))
        conn.commit()


def test_embed_document_chunks_populates_embeddings(ingested_document):
    with patch("app.services.documents.embedding_pipeline.embed_texts") as mock_embed:
        mock_embed.return_value = [_fake_vector(0.5)] * ingested_document.chunk_count
        result = embed_document_chunks(ingested_document.document_id)

    assert result.chunks_embedded == ingested_document.chunk_count
    assert result.chunks_already_embedded == 0

    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select count(*) from document_chunks where document_id = %s and embedding is not null",
                (ingested_document.document_id,),
            )
            assert cur.fetchone()[0] == ingested_document.chunk_count


def test_embed_document_chunks_is_idempotent(ingested_document):
    with patch("app.services.documents.embedding_pipeline.embed_texts") as mock_embed:
        mock_embed.return_value = [_fake_vector(0.5)] * ingested_document.chunk_count
        embed_document_chunks(ingested_document.document_id)

        # Second run: nothing left to embed, embed_texts must not be called again.
        mock_embed.reset_mock()
        second = embed_document_chunks(ingested_document.document_id)

    assert second.chunks_embedded == 0
    assert second.chunks_already_embedded == ingested_document.chunk_count
    mock_embed.assert_not_called()


def test_search_similar_chunks_returns_nearest_by_cosine_distance(ingested_document):
    # Embed the document's real chunk(s) with one fake vector, then search
    # with a query that embeds (via the mock) to the *same* vector — cosine
    # distance to itself must be ~0, i.e. similarity ~1.
    target_vector = _fake_vector(0.7)
    with patch("app.services.documents.embedding_pipeline.embed_texts") as mock_embed:
        mock_embed.return_value = [target_vector] * ingested_document.chunk_count
        embed_document_chunks(ingested_document.document_id)

    with patch("app.services.documents.retrieval.embed_texts") as mock_query_embed:
        mock_query_embed.return_value = [target_vector]
        results = search_similar_chunks("anything (mocked embedding)", top_k=3, document_id=ingested_document.document_id)

    assert len(results) >= 1
    assert results[0].document_id == ingested_document.document_id
    assert results[0].similarity == pytest.approx(1.0, abs=1e-4)
    assert results[0].page_number == 1


def test_search_similar_chunks_respects_document_id_filter(ingested_document, tmp_path):
    other_bytes = _sample_pdf_bytes(tmp_path, "A completely unrelated second document about logistics.")
    other = ingest_pdf(other_bytes, "other_doc.pdf")
    try:
        with patch("app.services.documents.embedding_pipeline.embed_texts") as mock_embed:
            mock_embed.return_value = [_fake_vector(0.1)] * ingested_document.chunk_count
            embed_document_chunks(ingested_document.document_id)
            mock_embed.return_value = [_fake_vector(0.9)] * other.chunk_count
            embed_document_chunks(other.document_id)

        with patch("app.services.documents.retrieval.embed_texts") as mock_query_embed:
            mock_query_embed.return_value = [_fake_vector(0.1)]
            results = search_similar_chunks("query", top_k=10, document_id=ingested_document.document_id)

        assert all(r.document_id == ingested_document.document_id for r in results)
    finally:
        with psycopg.connect(DSN) as conn:
            with conn.cursor() as cur:
                cur.execute("delete from document_chunks where document_id = %s", (other.document_id,))
                cur.execute("delete from documents where id = %s", (other.document_id,))
            conn.commit()


def test_search_similar_chunks_rejects_empty_query(ingested_document):
    with pytest.raises(ValueError, match="cannot be empty"):
        search_similar_chunks("   ")


def test_search_similar_chunks_rejects_nonpositive_top_k(ingested_document):
    with pytest.raises(ValueError, match="top_k must be positive"):
        search_similar_chunks("hello", top_k=0)
