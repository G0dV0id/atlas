from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api import app, get_db


def test_symbols_and_files_endpoints(db_session, sample_repo, sample_file, sample_symbol):
    db_session.add(sample_repo)
    db_session.add(sample_file)
    db_session.add(sample_symbol)
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    # List files
    res = client.get(f"/repos/{sample_repo.id}/files")
    assert res.status_code == 200
    files_data = res.json()
    assert len(files_data) == 1
    assert files_data[0]["path"] == "src/auth/login.py"

    # List folders
    res = client.get(f"/repos/{sample_repo.id}/folders")
    assert res.status_code == 200
    assert "src/auth" in res.json()["folders"]

    # File detail
    res = client.get(f"/repos/{sample_repo.id}/files/{sample_file.id}")
    assert res.status_code == 200
    detail = res.json()
    assert detail["path"] == "src/auth/login.py"
    assert len(detail["symbols"]) == 1

    # List symbols paginated
    res = client.get(f"/repos/{sample_repo.id}/symbols?page=1&page_size=10")
    assert res.status_code == 200
    symbols_data = res.json()
    assert symbols_data["total"] == 1
    assert len(symbols_data["items"]) == 1
    assert symbols_data["items"][0]["name"] == "login"

    app.dependency_overrides = {}


def test_ask_endpoint_grounded(db_session, sample_repo, sample_file, sample_symbol, monkeypatch):
    sample_repo.status = "indexed"
    db_session.add(sample_repo)
    db_session.add(sample_file)
    db_session.add(sample_symbol)
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    # Mock retrieval hits
    def mock_retrieve_hits(repo_id, vector, top_k=20, symbol_type=None):
        return [
            SimpleNamespace(
                id=sample_symbol.id,
                score=0.95,
                payload={
                    "symbol_id": sample_symbol.id,
                    "symbol_type": sample_symbol.symbol_type,
                    "name": sample_symbol.name,
                    "parent_class": sample_symbol.parent_class,
                    "file_path": sample_file.path,
                    "start_line": sample_symbol.start_line,
                    "end_line": sample_symbol.end_line,
                    "signature": sample_symbol.signature,
                },
            )
        ]

    monkeypatch.setattr("app.hybrid_search.search_similar_symbols", mock_retrieve_hits)

    res = client.post(
        f"/repos/{sample_repo.id}/ask",
        json={"question": "How do users log in?"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "answer" in data
    assert len(data["citations"]) >= 1
    assert data["citations"][0]["file_path"] == "src/auth/login.py"

    app.dependency_overrides = {}
