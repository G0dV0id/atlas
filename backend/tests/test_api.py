from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api import app, get_db
from app.models import Repo


def test_health_root():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_live():
    client = TestClient(app)
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_ready_db_down(db_session, monkeypatch):
    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    def mock_fail(*args, **kwargs):
        raise Exception("DB Down")

    monkeypatch.setattr(db_session, "execute", mock_fail)
    response = client.get("/health/ready")
    assert response.status_code == 503
    app.dependency_overrides = {}


def test_health_ready_ok(db_session, monkeypatch):
    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session
    monkeypatch.setattr("app.health.qdrant_client.get_collections", lambda: SimpleNamespace(collections=[]))
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    app.dependency_overrides = {}


def test_create_repo(db_session, monkeypatch):
    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    # Mock background task so it doesn't clone during test
    monkeypatch.setattr("app.api.ingest_repository", lambda repo_id, url: None)

    response = client.post("/repos", json={"github_url": "https://github.com/test/repo"})
    assert response.status_code == 202
    data = response.json()
    assert data["url"] == "https://github.com/test/repo"
    assert data["status"] == "pending"
    app.dependency_overrides = {}


def test_list_repos(db_session, sample_repo):
    db_session.add(sample_repo)
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    response = client.get("/repos")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == sample_repo.id
    app.dependency_overrides = {}


def test_get_repo_not_found(db_session):
    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    response = client.get("/repos/999")
    assert response.status_code == 404
    assert "not found" in response.json()["message"].lower()
    app.dependency_overrides = {}


def test_delete_repo(db_session, sample_repo, monkeypatch):
    db_session.add(sample_repo)
    db_session.commit()

    # Mock qdrant delete
    monkeypatch.setattr("app.api.delete_repo_collection", lambda x: None)

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    response = client.delete(f"/repos/{sample_repo.id}")
    assert response.status_code == 204

    # Verify it's gone
    assert db_session.get(Repo, sample_repo.id) is None
    app.dependency_overrides = {}


def test_metrics_and_costs_endpoints(db_session, sample_repo):
    db_session.add(sample_repo)
    db_session.commit()

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    # Test /metrics
    res = client.get("/metrics")
    assert res.status_code == 200
    data = res.json()
    assert "operations" in data
    assert "total_tokens" in data

    # Test /repos/{id}/costs
    res_cost = client.get(f"/repos/{sample_repo.id}/costs")
    assert res_cost.status_code == 200
    cost_data = res_cost.json()
    assert "total_cost_usd" in cost_data
    assert "operations" in cost_data
    assert "disclaimer" in cost_data

    # Test not found repo cost
    res_not_found = client.get("/repos/9999/costs")
    assert res_not_found.status_code == 404

    app.dependency_overrides = {}
