import os
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest

from app.errors import NotFoundError
from app.ingest import DiscoveredFile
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


def test_parser_failure_marks_ingestion_failed_and_persists_no_partial_file(
    db_session, monkeypatch, tmp_path
):
    import app.pipeline as pipeline

    repo = Repo(url="https://github.com/test/parser-failure", clone_path="", status="pending")
    db_session.add(repo)
    db_session.commit()

    source_file = tmp_path / "broken.py"
    source_file.write_text("def broken(:", encoding="utf-8")

    @contextmanager
    def keep_session_open():
        yield db_session

    clone_root = tmp_path / "clones"
    monkeypatch.setattr(pipeline, "CLONE_ROOT", str(clone_root))
    monkeypatch.setattr(pipeline, "SessionLocal", keep_session_open)

    def fake_clone(_url, dest):
        os.makedirs(dest, exist_ok=True)
        return "commit-sha"

    monkeypatch.setattr(pipeline, "clone_repo", fake_clone)
    monkeypatch.setattr(
        pipeline,
        "discover_source_files",
        lambda _root: iter([DiscoveredFile(source_file, "broken.py", "python")]),
    )
    monkeypatch.setattr(pipeline, "read_file_safely", lambda _path: "def broken(:")
    monkeypatch.setattr(
        pipeline,
        "extract_symbols",
        lambda *_args: (_ for _ in ()).throw(ValueError("parser failed")),
    )

    with pytest.raises(ValueError, match="parser failed"):
        ingest_repository(repo.id, repo.url)

    db_session.refresh(repo)
    assert repo.status == "failed"
    assert db_session.query(File).filter(File.repo_id == repo.id).count() == 0
