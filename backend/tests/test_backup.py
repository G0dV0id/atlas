import subprocess
from unittest.mock import MagicMock, patch

from app.backup import backup_postgres, backup_qdrant, restore_postgres


def test_backup_postgres_success():
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        res = backup_postgres("/tmp/backup.sql")
        assert res is True
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        assert "pg_dump" in args
        assert "/tmp/backup.sql" in args


def test_backup_postgres_failure():
    with patch("subprocess.run", side_effect=subprocess.SubprocessError("Failed")):
        res = backup_postgres("/tmp/backup.sql")
        assert res is False


def test_restore_postgres_success():
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        res = restore_postgres("/tmp/backup.sql")
        assert res is True
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        assert "psql" in args


def test_restore_postgres_failure():
    with patch("subprocess.run", side_effect=FileNotFoundError("psql not found")):
        res = restore_postgres("/tmp/backup.sql")
        assert res is False


def test_backup_qdrant_success():
    mock_collections_resp = MagicMock()
    mock_collections_resp.status_code = 200
    mock_collections_resp.json.return_value = {"result": {"collections": [{"name": "repo_1"}, {"name": "repo_2"}]}}

    mock_snap_resp = MagicMock()
    mock_snap_resp.status_code = 200
    mock_snap_resp.json.return_value = {"result": {"name": "snap_123.snapshot"}}

    mock_client = MagicMock()
    mock_client.get.return_value = mock_collections_resp
    mock_client.post.return_value = mock_snap_resp

    with patch("httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value = mock_client
        snaps = backup_qdrant("/tmp/qdrant_snaps")
        assert snaps == ["repo_1:snap_123.snapshot", "repo_2:snap_123.snapshot"]


def test_backup_qdrant_collection_list_failure():
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_resp.text = "Internal Error"

    mock_client = MagicMock()
    mock_client.get.return_value = mock_resp

    with patch("httpx.Client") as mock_client_cls:
        mock_client_cls.return_value.__enter__.return_value = mock_client
        snaps = backup_qdrant("/tmp")
        assert snaps == []


def test_backup_qdrant_client_exception():
    with patch("httpx.Client", side_effect=Exception("Connection refused")):
        snaps = backup_qdrant("/tmp")
        assert snaps == []
