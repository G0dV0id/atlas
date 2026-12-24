"""
Unit tests for repository ingestion and file filtering.
"""

from pathlib import Path
from unittest.mock import MagicMock

from app.ingest import (
    EXTENSION_LANGUAGE_MAP,
    IGNORED_DIR_NAMES,
    MAX_FILE_SIZE_BYTES,
    clone_repo,
    discover_source_files,
    read_file_safely,
)


def test_extension_map():
    assert EXTENSION_LANGUAGE_MAP[".py"] == "python"
    assert EXTENSION_LANGUAGE_MAP[".js"] == "javascript"
    assert EXTENSION_LANGUAGE_MAP[".ts"] == "typescript"
    assert ".rs" not in EXTENSION_LANGUAGE_MAP
    assert "node_modules" in IGNORED_DIR_NAMES
    assert MAX_FILE_SIZE_BYTES == 500_000


def test_discover_source_files_filtering(tmp_path: Path):
    # Setup files and ignored folders
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "valid.py").write_text("print('hello')", encoding="utf-8")
    (src_dir / "component.tsx").write_text("export const C = () => <div/>;", encoding="utf-8")
    (src_dir / "ignored.txt").write_text("not code", encoding="utf-8")
    (src_dir / "bundle.min.js").write_text("var a=1;", encoding="utf-8")
    (src_dir / "empty.py").write_text("", encoding="utf-8")

    # Ignored directory
    node_modules = tmp_path / "node_modules"
    node_modules.mkdir()
    (node_modules / "pkg.js").write_text("console.log()", encoding="utf-8")

    # Discover
    discovered = list(discover_source_files(str(tmp_path)))
    rel_paths = {d.relative_path.replace("\\", "/") for d in discovered}

    assert "src/valid.py" in rel_paths
    assert "src/component.tsx" in rel_paths
    assert "src/ignored.txt" not in rel_paths
    assert "src/bundle.min.js" not in rel_paths
    assert "src/empty.py" not in rel_paths
    assert not any("node_modules" in p for p in rel_paths)


def test_read_file_safely(tmp_path: Path):
    valid_file = tmp_path / "test.py"
    valid_file.write_text("valid text content", encoding="utf-8")
    assert read_file_safely(valid_file) == "valid text content"

    binary_file = tmp_path / "binary.py"
    binary_file.write_bytes(b"\x80\x81\x82\xff\xfe")
    assert read_file_safely(binary_file) is None


def test_clone_repo_mocked(monkeypatch, tmp_path: Path):
    mock_git_repo = MagicMock()
    mock_git_repo.head.commit.hexsha = "1234567890abcdef"

    mock_clone_from = MagicMock(return_value=mock_git_repo)
    monkeypatch.setattr("git.Repo.clone_from", mock_clone_from)

    dest = str(tmp_path / "cloned_repo")
    sha = clone_repo("https://github.com/pallets/flask", dest)

    assert sha == "1234567890abcdef"
    mock_clone_from.assert_called_once_with("https://github.com/pallets/flask", dest, depth=1)
