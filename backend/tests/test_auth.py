"""
Unit tests for API key authentication and route protection.
"""

from fastapi.testclient import TestClient

from app.api import app, get_db
from app.auth import get_configured_api_keys


def test_auth_disabled_by_default(db_session, monkeypatch):
    monkeypatch.setattr("app.config.settings.atlas_api_keys", None)
    assert get_configured_api_keys() == set()

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    res = client.get("/repos")
    assert res.status_code == 200
    app.dependency_overrides = {}


def test_auth_enabled_enforces_tokens(db_session, monkeypatch):
    monkeypatch.setattr("app.config.settings.atlas_api_keys", "secret-key-1,secret-key-2")
    assert get_configured_api_keys() == {"secret-key-1", "secret-key-2"}

    client = TestClient(app)
    app.dependency_overrides[get_db] = lambda: db_session

    # 1. Health check is exempt
    health_res = client.get("/health")
    assert health_res.status_code == 200

    # 2. Unauthenticated protected endpoint returns 401
    unauth_res = client.get("/repos")
    assert unauth_res.status_code == 401
    assert "token" in unauth_res.json()["message"].lower() or "unauthorized" in unauth_res.json()["error_code"]

    # 3. Invalid token returns 401
    invalid_res = client.get("/repos", headers={"Authorization": "Bearer wrong-key"})
    assert invalid_res.status_code == 401

    # 4. Valid Bearer token succeeds
    valid_res = client.get("/repos", headers={"Authorization": "Bearer secret-key-1"})
    assert valid_res.status_code == 200

    # 5. Valid X-API-Key header succeeds
    valid_header_res = client.get("/repos", headers={"X-API-Key": "secret-key-2"})
    assert valid_header_res.status_code == 200

    app.dependency_overrides = {}
