"""Tests for app.services.agents.llm — mocked, matching
test_embeddings_gemini.py's approach (the same sandbox network restriction
applies to generate_content as to embed_content; see docs/ARCHITECTURE.md §5b)."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services.agents.llm import AnthropicLLMClient, GeminiLLMClient, LLMUnavailable, get_llm_client


def _fake_settings(provider: str, gemini_key: str | None = None, anthropic_key: str | None = None):
    return SimpleNamespace(
        llm_provider=provider,
        gemini_api_key=SimpleNamespace(get_secret_value=lambda: gemini_key) if gemini_key else None,
        gemini_model="gemini-2.5-flash",
        anthropic_api_key=SimpleNamespace(get_secret_value=lambda: anthropic_key) if anthropic_key else None,
        llm_model="claude-sonnet-5-5",
    )


def test_get_llm_client_gemini_without_key_raises():
    with pytest.raises(LLMUnavailable, match="No GEMINI_API_KEY"):
        get_llm_client(_fake_settings("gemini"))


def test_get_llm_client_gemini_with_key_returns_gemini_client():
    client = get_llm_client(_fake_settings("gemini", gemini_key="fake-key"))
    assert isinstance(client, GeminiLLMClient)


def test_get_llm_client_anthropic_without_key_raises():
    with pytest.raises(LLMUnavailable, match="No ANTHROPIC_API_KEY"):
        get_llm_client(_fake_settings("anthropic"))


def test_get_llm_client_anthropic_with_key_returns_anthropic_client():
    client = get_llm_client(_fake_settings("anthropic", anthropic_key="fake-key"))
    assert isinstance(client, AnthropicLLMClient)


def test_get_llm_client_unknown_provider_raises():
    with pytest.raises(LLMUnavailable, match="Unknown DEALIQ_LLM_PROVIDER"):
        get_llm_client(_fake_settings("ollama"))


def test_anthropic_client_complete_raises_not_implemented():
    client = AnthropicLLMClient("fake-key", "claude-sonnet-5-5")
    with pytest.raises(LLMUnavailable, match="not implemented"):
        client.complete("system", "user")


def test_gemini_client_complete_success_with_mocked_sdk():
    client = GeminiLLMClient("fake-key", "gemini-2.5-flash")
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = SimpleNamespace(text="A mocked research brief.")
        result = client.complete("system prompt", "user prompt")
    assert result == "A mocked research brief."


def test_gemini_client_complete_raises_on_empty_response():
    from app.services.agents.llm import LLMCallFailed

    client = GeminiLLMClient("fake-key", "gemini-2.5-flash")
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.return_value = SimpleNamespace(text=None)
        with pytest.raises(LLMCallFailed, match="no text"):
            client.complete("system prompt", "user prompt")


def test_gemini_client_complete_wraps_underlying_exception():
    from app.services.agents.llm import LLMCallFailed

    client = GeminiLLMClient("fake-key", "gemini-2.5-flash")
    with patch("google.genai.Client") as mock_client_cls:
        mock_client_cls.return_value.models.generate_content.side_effect = RuntimeError("connection refused")
        with pytest.raises(LLMCallFailed, match="connection refused"):
            client.complete("system prompt", "user prompt")
