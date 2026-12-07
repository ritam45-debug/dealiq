"""Gemini text-embedding-004 client.

Thin wrapper, not a pure function — it makes a real network call. Kept
separate from the retrieval/pipeline logic below so the LLM boundary is a
single, easily-mocked seam: `embed_texts()` is the only function in this
module, and everything above it (embedding_pipeline.py, retrieval.py) only
ever calls this one function, never the SDK directly.

As of this phase, a live call to this function from DEALIQ's own sandboxed
development environment fails with a proxy-level 403 (the egress allowlist
does not include generativelanguage.googleapis.com) — this mirrors the
exact NSE/BSE situation documented in app/services/ingestion/base.py: the
code is correct and the API key is configured, but live verification from
this specific sandbox is blocked at the network layer, not by the API
itself. See docs/ARCHITECTURE.md §5a for how this was checked and what it
means for anyone running this outside the sandbox (a normal cloud host or
local machine has no such restriction).
"""

from __future__ import annotations

from app.core.config import get_settings


class EmbeddingsUnavailable(RuntimeError):
    """Raised when no Gemini API key is configured, or the selected LLM
    provider isn't Gemini. Never silently returns a zero-vector or a fabricated
    embedding — a missing embedding must fail loudly, not produce nonsense
    nearest-neighbour results downstream."""


class EmbeddingsCallFailed(RuntimeError):
    """Raised when the Gemini API call itself fails (network, auth, quota,
    malformed request). Wraps the underlying exception's message rather than
    swallowing it."""


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts with Gemini text-embedding-004, returning one
    vector per input text, in the same order. Raises EmbeddingsUnavailable if
    no Gemini key is configured, EmbeddingsCallFailed if the API call itself
    errors (including network/proxy failures)."""
    if not texts:
        raise ValueError("texts list cannot be empty")

    settings = get_settings()
    if not (settings.gemini_api_key and settings.gemini_api_key.get_secret_value()):
        raise EmbeddingsUnavailable(
            "No GEMINI_API_KEY configured. Embeddings require a Gemini API key "
            "(set GEMINI_API_KEY in backend/.env) — see app/services/embeddings/gemini.py."
        )

    try:
        from google import genai
        from google.genai import types
    except ImportError as e:
        raise EmbeddingsUnavailable(
            "The google-genai package is not installed. Run: pip install google-genai"
        ) from e

    try:
        client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
        response = client.models.embed_content(
            model=settings.gemini_embedding_model,
            contents=texts,
            config=types.EmbedContentConfig(output_dimensionality=settings.gemini_embedding_dimensions),
        )
    except Exception as e:  # network, proxy, auth, quota — all surfaced with their real message, not hidden
        raise EmbeddingsCallFailed(f"Gemini embed_content call failed: {e}") from e

    vectors = [list(e.values) for e in response.embeddings]
    if len(vectors) != len(texts):
        raise EmbeddingsCallFailed(
            f"Gemini returned {len(vectors)} embeddings for {len(texts)} input texts — mismatch, refusing to use them"
        )
    for v in vectors:
        if len(v) != settings.gemini_embedding_dimensions:
            raise EmbeddingsCallFailed(
                f"Gemini returned a {len(v)}-dimensional embedding; expected {settings.gemini_embedding_dimensions} "
                f"(the document_chunks.embedding column is a fixed vector({settings.gemini_embedding_dimensions}))"
            )
    return vectors
