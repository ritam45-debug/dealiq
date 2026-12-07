"""Tests for app.services.embeddings.gemini.

Most of these mock google.genai.Client so the dimension/count validation
logic is tested without a network call. One test (marked live_llm) makes a
real call and is skipped by default — see its docstring for why, and
docs/ARCHITECTURE.md §5a for the documented sandbox network restriction.
"""

import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core.config import get_settings
from app.services.embeddings.gemini import EmbeddingsCallFailed, EmbeddingsUnavailable, embed_texts


def _fake_response(vectors: list[list[float]]):
    return SimpleNamespace(embeddings=[SimpleNamespace(values=v) for v in vectors])


def _fake_settings(api_key: str | None):
    return SimpleNamespace(
        gemini_api_key=SimpleNamespace(get_secret_value=lambda: api_key) if api_key else None,
        gemini_model="gemini-2.5-flash",
        gemini_embedding_model="text-embedding-004",
        gemini_embedding_dimensions=768,
    )


def test_embed_texts_rejects_empty_list():
    with pytest.raises(ValueError, match="cannot be empty"):
        embed_texts([])


def test_embed_texts_without_api_key_raises_unavailable(monkeypatch):
    monkeypatch.setattr("app.services.embeddings.gemini.get_settings", lambda: _fake_settings(None))
    with pytest.raises(EmbeddingsUnavailable, match="No GEMINI_API_KEY"):
        embed_texts(["hello"])


def test_embed_texts_success_with_mocked_client(monkeypatch):
    monkeypatch.setattr("app.services.embeddings.gemini.get_settings", lambda: _fake_settings("test-key-not-real"))
    fake_vector = [0.1] * 768
    with patch("google.genai.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.models.embed_content.return_value = _fake_response([fake_vector, fake_vector])
        result = embed_texts(["chunk one", "chunk two"])
    assert len(result) == 2
    assert len(result[0]) == 768
    assert result[0] == fake_vector


def test_embed_texts_rejects_dimension_mismatch(monkeypatch):
    monkeypatch.setattr("app.services.embeddings.gemini.get_settings", lambda: _fake_settings("test-key-not-real"))
    wrong_dim_vector = [0.1] * 10  # not 768
    with patch("google.genai.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value
        mock_client.models.embed_content.return_value = _fake_response([wrong_dim_vector])
        with pytest.raises(EmbeddingsCallFailed, match="10-dimensional"):
            embed_texts(["one chunk"])


def test_embed_texts_rejects_count_mismatch(monkeypatch):
    monkeypatch.setattr("app.services.embeddings.gemini.get_settings", lambda: _fake_settings("test-key-not-real"))
    fake_vector = [0.1] * 768
    with patch("google.genai.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value
        # Asked to embed 2 texts, Gemini (in this mocked failure) only returns 1
        mock_client.models.embed_content.return_value = _fake_response([fake_vector])
        with pytest.raises(EmbeddingsCallFailed, match="mismatch"):
            embed_texts(["chunk one", "chunk two"])


def test_embed_texts_wraps_underlying_exception(monkeypatch):
    monkeypatch.setattr("app.services.embeddings.gemini.get_settings", lambda: _fake_settings("test-key-not-real"))
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.embed_content.side_effect = RuntimeError("connection refused")
        with pytest.raises(EmbeddingsCallFailed, match="connection refused"):
            embed_texts(["hello"])


@pytest.mark.live_llm
@pytest.mark.skipif(os.environ.get("DEALIQ_ALLOW_LIVE_LLM") != "1", reason="set DEALIQ_ALLOW_LIVE_LLM=1 on a host with real internet access")
def test_embed_texts_live_call():
    """Real call to the Gemini API. In this project's own sandboxed dev
    environment this fails with a proxy-level 403 (generativelanguage.
    googleapis.com is not on the egress allowlist) even with a valid,
    configured API key — the same situation documented for the NSE/BSE
    adapters in app/services/ingestion/base.py. Run this on a host without
    that restriction (a normal cloud VM, CI runner with open egress, or a
    developer's own machine) to actually verify the key and the wiring."""
    vectors = embed_texts(["Tata Consumer Products FY2024 revenue was Rs 15,206 crore."])
    assert len(vectors) == 1
    assert len(vectors[0]) == get_settings().gemini_embedding_dimensions
