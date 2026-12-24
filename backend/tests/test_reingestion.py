from unittest.mock import MagicMock, patch

import pytest

from app.errors import NotFoundError
from app.models import File, Repo, Symbol
from app.pipeline import ingest_repository
from app.reingestion import reingest_repo


def test_reingest_repo_not_found(db_session):
    mock_tasks = MagicMock()
    with pytest.raises(NotFoundError):
        reingest_repo(db_session, 99999, mock_tasks)


def test_reingest_repo_success(db_session):
    repo = Repo(url="https://github.com/test/reingest-repo", clone_path="/tmp/reingest", status="indexed")
    db_session.add(repo)
    db_session.commit()

    file_record = File(repo_id=repo.id, path="main.py", language="python", content="def main(): pass", sha="sha123")
    db_session.add(file_record)
    db_session.commit()

    sym = Symbol(
        file_id=file_record.id,
        name="main",
        symbol_type="function",
        start_line=1,
        end_line=5,
        source_code="def main(): pass",
    )
    db_session.add(sym)
    db_session.commit()

    mock_tasks = MagicMock()

    with (
        patch("app.reingestion.delete_repo_collection") as mock_del_vec,
        patch("app.reingestion.invalidate_bm25_cache") as mock_inv_bm25,
    ):
        updated_repo = reingest_repo(db_session, repo.id, mock_tasks)

        assert updated_repo.status == "pending"
        mock_del_vec.assert_called_once_with(repo.id)
        mock_inv_bm25.assert_called_once_with(repo.id)
        mock_tasks.add_task.assert_called_once_with(ingest_repository, repo.id, repo.url)

        # Confirm files and symbols deleted
        remaining_files = db_session.query(File).filter(File.repo_id == repo.id).all()
        assert len(remaining_files) == 0
