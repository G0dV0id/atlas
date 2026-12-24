from unittest.mock import patch

from app.tasks import embed_repository_task, ingest_repository_task


def test_ingest_repository_task():
    with patch("app.pipeline.ingest_repository") as mock_ingest:
        ingest_repository_task(42, "https://github.com/test/repo")
        mock_ingest.assert_called_once_with(42, "https://github.com/test/repo")


def test_embed_repository_task():
    with patch("app.embed_pipeline.embed_repository") as mock_embed:
        embed_repository_task(42)
        mock_embed.assert_called_once_with(42)
