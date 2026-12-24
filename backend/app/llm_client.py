"""
Centralized LLM & Embedding client factory with multi-provider support:
- OpenAI (default)
- Google Gemini (free API key via OpenAI-compatible endpoint)
- Anthropic Claude
- Mock provider for offline/testing
"""

from anthropic import Anthropic
from openai import OpenAI

from app.config import settings

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def get_openai_client() -> OpenAI:
    """
    Returns an OpenAI client instance.
    If GEMINI_API_KEY (or GOOGLE_API_KEY) is provided and OPENAI_API_KEY is not set,
    automatically configures the client to point to Google Gemini's OpenAI-compatible endpoint.
    """
    if settings.effective_gemini_key and not settings.openai_api_key:
        return OpenAI(
            api_key=settings.effective_gemini_key,
            base_url=settings.openai_base_url or GEMINI_BASE_URL,
        )

    return OpenAI(
        api_key=settings.openai_api_key or "sk-dummy",
        base_url=settings.openai_base_url,
    )


def get_anthropic_client() -> Anthropic | None:
    """Returns an Anthropic client if configured, otherwise None."""
    if settings.anthropic_api_key:
        return Anthropic(
            api_key=settings.anthropic_api_key,
            base_url=settings.anthropic_base_url,
        )
    return None


def get_llm_model() -> str:
    """
    Returns the effective LLM model name.
    If Gemini key is present and model is still default 'gpt-4o',
    auto-switches to 'gemini-1.5-flash' for immediate zero-config compatibility.
    """
    if settings.effective_gemini_key and not settings.openai_api_key and settings.llm_model == "gpt-4o":
        return "gemini-1.5-flash"
    return settings.llm_model


def get_embedding_model_and_dim() -> tuple[str, int]:
    """
    Returns (model_name, dimension).
    If Gemini key is present and embedding model is still default 'text-embedding-3-small',
    auto-switches to 'text-embedding-004' (768 dimensions).
    """
    if settings.effective_gemini_key and not settings.openai_api_key and settings.embedding_model == "text-embedding-3-small":
        return "text-embedding-004", 768
    return settings.embedding_model, settings.embedding_dimensions
