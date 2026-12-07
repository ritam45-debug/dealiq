"""LLM provider access, behind one interface — agent code never calls a
provider SDK directly (docs/ARCHITECTURE.md §5a).

Mirrors app/services/embeddings/gemini.py's discipline: one function per
concern (`LLMClient.complete`), clear typed errors instead of a silent
fallback, and no fabricated output if the call fails.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.core.config import Settings, get_settings


class LLMUnavailable(RuntimeError):
    """Raised when the configured provider has no API key, or an
    unsupported provider is selected."""


class LLMCallFailed(RuntimeError):
    """Raised when the provider API call itself fails (network, auth, quota)."""


class LLMClient(ABC):
    """A chat-completion call, nothing more. Agents build the prompt (always
    including an explicit instruction to only use the facts/context they
    were given, never to invent a figure) and parse the response themselves;
    this interface does not know what an "agent" is."""

    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return the model's text response to one system+user prompt pair."""


class GeminiLLMClient(LLMClient):
    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:
            raise LLMUnavailable("The google-genai package is not installed. Run: pip install google-genai") from e

        try:
            client = genai.Client(api_key=self._api_key)
            response = client.models.generate_content(
                model=self._model,
                contents=user_prompt,
                config=types.GenerateContentConfig(system_instruction=system_prompt),
            )
        except Exception as e:  # network, proxy, auth, quota — surfaced with the real message, not hidden
            raise LLMCallFailed(f"Gemini generate_content call failed: {e}") from e

        text = response.text
        if text is None:
            raise LLMCallFailed("Gemini returned no text in its response (possibly blocked by a safety filter)")
        return text


class AnthropicLLMClient(LLMClient):
    """Alternate backend (DEALIQ_LLM_PROVIDER=anthropic). Not implemented in
    this phase — the anthropic package isn't installed and no call has been
    wired or tested. Raising here is deliberate: a stub that silently no-ops
    would look identical to a working client until someone tried to use it."""

    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMUnavailable(
            "DEALIQ_LLM_PROVIDER=anthropic is not implemented yet in this phase — "
            "only GeminiLLMClient has been built and tested. See docs/ARCHITECTURE.md §5a."
        )


def get_llm_client(settings: Settings | None = None) -> LLMClient:
    """Build the LLMClient for the configured provider. Raises LLMUnavailable
    if the provider has no API key — never returns a client that will
    silently fail on first use."""
    settings = settings or get_settings()

    if settings.llm_provider == "gemini":
        if not (settings.gemini_api_key and settings.gemini_api_key.get_secret_value()):
            raise LLMUnavailable("No GEMINI_API_KEY configured, and DEALIQ_LLM_PROVIDER=gemini.")
        return GeminiLLMClient(settings.gemini_api_key.get_secret_value(), settings.gemini_model)

    if settings.llm_provider == "anthropic":
        if not (settings.anthropic_api_key and settings.anthropic_api_key.get_secret_value()):
            raise LLMUnavailable("No ANTHROPIC_API_KEY configured, and DEALIQ_LLM_PROVIDER=anthropic.")
        return AnthropicLLMClient(settings.anthropic_api_key.get_secret_value(), settings.llm_model)

    raise LLMUnavailable(f"Unknown DEALIQ_LLM_PROVIDER='{settings.llm_provider}'; expected 'gemini' or 'anthropic'.")
