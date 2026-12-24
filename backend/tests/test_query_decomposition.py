from types import SimpleNamespace
from unittest.mock import patch

from app.query_decomposition import decompose_query


def test_decompose_query_mock_provider(monkeypatch):
    monkeypatch.setattr("app.config.settings.use_mock_providers", True)
    res = decompose_query("How does user auth work?")
    assert res == ["How does user auth work?"]


def test_decompose_query_openai(monkeypatch):
    monkeypatch.setattr("app.config.settings.use_mock_providers", False)
    monkeypatch.setattr("app.config.settings.openai_api_key", "real-test-key")
    monkeypatch.setattr("app.query_decomposition.GENERATION_MODEL", "gpt-4o")

    mock_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="1. authenticate user\n2. jwt token verification\n3. password hashing"))],
        usage=SimpleNamespace(prompt_tokens=15, completion_tokens=10),
    )

    with patch("app.query_decomposition._openai_client") as mock_client:
        mock_client.chat.completions.create.return_value = mock_resp
        queries = decompose_query("How does login work?")
        assert len(queries) == 3
        assert "authenticate user" in queries
        assert "jwt token verification" in queries


def test_decompose_query_anthropic(monkeypatch):
    monkeypatch.setattr("app.config.settings.use_mock_providers", False)
    monkeypatch.setattr("app.config.settings.openai_api_key", "real-test-key")
    monkeypatch.setattr("app.query_decomposition.GENERATION_MODEL", "claude-3-5-sonnet")

    mock_resp = SimpleNamespace(
        content=[
            SimpleNamespace(
                type="text",
                text="auth handler\nverify_password\nsession store",
            )
        ],
        usage=SimpleNamespace(input_tokens=12, output_tokens=8),
    )

    with patch("app.query_decomposition._anthropic_client") as mock_client:
        mock_client.messages.create.return_value = mock_resp
        queries = decompose_query("How does auth work?")
        assert len(queries) == 3
        assert "auth handler" in queries


def test_decompose_query_fallback_on_error(monkeypatch):
    monkeypatch.setattr("app.config.settings.use_mock_providers", False)
    monkeypatch.setattr("app.config.settings.openai_api_key", "real-test-key")

    with patch("app.query_decomposition._openai_client") as mock_client:
        mock_client.chat.completions.create.side_effect = Exception("API down")
        res = decompose_query("complex query")
        assert res == ["complex query"]
