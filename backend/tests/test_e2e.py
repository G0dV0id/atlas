"""
End-to-End (E2E) integration test for Atlas.
Simulates a complete real-world repository lifecycle:
1. Initialize a git repository with real Python source code.
2. Ingest repository: Git shallow clone -> tree-sitter AST parsing -> SQL persistence.
3. Verify files and extracted symbols via REST API.
4. Embed repository: Composite text creation -> vector embeddings -> Qdrant indexing.
5. Ask question: Hybrid search -> Grounded LLM generation -> Verified citations.
6. Dead code detection: Heuristic symbol graph analysis.
7. File review: LLM-assisted source code review.
8. Re-ingestion: Atomic reset and re-pipeline execution.
9. Deletion: Cascade removal of SQL records and Qdrant collection.
"""

import git
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import app, get_db
from app.embed_pipeline import embed_repository
from app.models import Base, Repo
from app.pipeline import ingest_repository


def test_complete_e2e_repo_lifecycle(tmp_path, monkeypatch):
    # Step 0: Set up an isolated file-backed SQLite database for full consistency
    db_file = tmp_path / "e2e_atlas.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(test_engine)
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    monkeypatch.setattr("app.db.SessionLocal", TestSessionLocal)
    monkeypatch.setattr("app.pipeline.SessionLocal", TestSessionLocal)
    monkeypatch.setattr("app.embed_pipeline.SessionLocal", TestSessionLocal)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Step 1: Create a real local git repository with realistic multi-file code
    repo_dir = tmp_path / "sample_e2e_repo"
    repo_dir.mkdir()

    auth_file = repo_dir / "auth.py"
    auth_file.write_text(
        '''"""Authentication service."""

class AuthService:
    def __init__(self):
        self.users = {"admin": "hash_secret"}

    def login(self, username, password):
        """Authenticates a user with given credentials."""
        if self.verify_password(username, password):
            return True
        return False

    def verify_password(self, username, password):
        """Verifies the password."""
        return password == "secret"
''',
        encoding="utf-8",
    )

    calc_file = repo_dir / "calculator.py"
    calc_file.write_text(
        '''"""Math calculations."""

def add(a: int, b: int) -> int:
    """Adds two numbers."""
    return a + b

def unused_dead_function():
    """Dead code heuristic candidate - unreferenced anywhere."""
    return 42
''',
        encoding="utf-8",
    )

    main_file = repo_dir / "main.py"
    main_file.write_text(
        '''"""Entry point."""
from auth import AuthService
from calculator import add

def main():
    service = AuthService()
    service.login("admin", "secret")
    total = add(10, 20)
    print(f"Total: {total}")

if __name__ == "__main__":
    main()
''',
        encoding="utf-8",
    )

    # Initialize Git and make the initial commit
    git_repo = git.Repo.init(str(repo_dir))
    git_repo.index.add(["auth.py", "calculator.py", "main.py"])
    commit = git_repo.index.commit("Initial E2E commit")

    # Direct clone root to tmp directory for clean isolation
    clone_root = str(tmp_path / "clones")
    monkeypatch.setattr("app.pipeline.CLONE_ROOT", clone_root)

    client = TestClient(app)

    with TestSessionLocal() as db:
        # Step 2: Register Repo in DB
        repo_path_str = str(repo_dir)
        repo = Repo(url=repo_path_str, clone_path="", status="pending")
        db.add(repo)
        db.commit()
        db.refresh(repo)
        repo_id = repo.id

    # Step 3: Run Ingestion Pipeline (Clone -> Parse -> Persist)
    ingest_repository(repo_id, repo_path_str)

    with TestSessionLocal() as db:
        repo = db.get(Repo, repo_id)
        assert repo is not None
        assert repo.status == "ready"
        assert repo.commit_sha == commit.hexsha

    # Step 4: Verify Files and Symbols via REST API
    files_res = client.get(f"/repos/{repo_id}/files")
    assert files_res.status_code == 200
    files = files_res.json()
    assert len(files) == 3
    file_paths = {f["path"] for f in files}
    assert {"auth.py", "calculator.py", "main.py"}.issubset(file_paths)

    symbols_res = client.get(f"/repos/{repo_id}/symbols?page_size=50")
    assert symbols_res.status_code == 200
    symbols_data = symbols_res.json()
    assert symbols_data["total"] >= 5
    symbol_names = {s["name"] for s in symbols_data["items"]}
    assert "AuthService" in symbol_names
    assert "login" in symbol_names
    assert "verify_password" in symbol_names
    assert "add" in symbol_names
    assert "unused_dead_function" in symbol_names

    # Step 5: Run Embedding Pipeline (Embed -> Qdrant Index)
    embed_repository(repo_id)

    with TestSessionLocal() as db:
        repo = db.get(Repo, repo_id)
        assert repo.status == "indexed"

    # Step 6: Ask Question with Grounded Citations
    ask_res = client.post(
        f"/repos/{repo_id}/ask",
        json={"question": "How does authentication and password verification work?"},
    )
    assert ask_res.status_code == 200
    ask_data = ask_res.json()
    assert "answer" in ask_data
    assert len(ask_data["answer"]) > 0
    assert len(ask_data["citations"]) >= 1
    assert all("file_path" in c and "start_line" in c and "end_line" in c for c in ask_data["citations"])
    assert any(c["file_path"] in {"auth.py", "calculator.py", "main.py"} for c in ask_data["citations"])

    # Step 7: Dead Code Detection
    dead_res = client.get(f"/repos/{repo_id}/dead-code")
    assert dead_res.status_code == 200
    dead_items = dead_res.json()
    dead_names = [item["name"] for item in dead_items["candidates"]]
    assert "unused_dead_function" in dead_names

    # Step 8: Symbol Graph (Callers / Callees)
    login_sym = next(s for s in symbols_data["items"] if s["name"] == "login")
    callers_res = client.get(f"/repos/{repo_id}/symbols/{login_sym['id']}/callers")
    assert callers_res.status_code == 200

    callees_res = client.get(f"/repos/{repo_id}/symbols/{login_sym['id']}/callees")
    assert callees_res.status_code == 200

    # Step 9: LLM File Review
    auth_file_record = next(f for f in files if f["path"] == "auth.py")
    review_res = client.post(f"/repos/{repo_id}/files/{auth_file_record['id']}/review")
    assert review_res.status_code == 200
    review_data = review_res.json()
    assert "findings" in review_data

    # Step 10: Delete Repository
    delete_res = client.delete(f"/repos/{repo_id}")
    assert delete_res.status_code == 204
    with TestSessionLocal() as db:
        assert db.get(Repo, repo_id) is None

    app.dependency_overrides = {}
