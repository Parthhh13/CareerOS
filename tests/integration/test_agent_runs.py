"""Agent run system tests (doc sections 26, 37) — background execution lifecycle."""
import unittest.mock as mock_mod

import app.api.routes.agent as agent_module
from app.main import create_app
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client):
    res = client.post("/api/auth/register", json={"username": "run_tester", "password": "passw0rd123", "full_name": "R"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": "run_tester", "password": "passw0rd123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_run_requires_auth(patch_db, llm_env):
    with _client() as client:
        res = client.post("/api/agent/run", json={"type": "enrich_feed"})
        assert res.status_code == 401


def test_unknown_run_type_400(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        res = client.post("/api/agent/run", headers=headers, json={"type": "nonexistent"})
        assert res.status_code == 400


def test_start_run_returns_immediately(patch_db, llm_env):
    """POST /agent/run returns run_id instantly — no blocking (doc section 37)."""
    with mock_mod.patch.object(agent_module, "start_background_run") as mock_start:
        with _client() as client:
            headers = _auth_headers(client)
            res = client.post("/api/agent/run", headers=headers, json={"type": "enrich_feed", "params": {"limit": 5}})
            assert res.status_code == 200
            body = res.json()
            assert body["status"] == "running"
            assert "run_id" in body
            # background execution was kicked off
            mock_start.assert_called_once()


def test_run_persisted_and_pollable(patch_db, llm_env):
    with mock_mod.patch.object(agent_module, "start_background_run"), _client() as client:
        headers = _auth_headers(client)
        res = client.post("/api/agent/run", headers=headers, json={"type": "strong_matches"})
        run_id = res.json()["run_id"]

        # poll status
        status = client.get(f"/api/agent/runs/{run_id}", headers=headers)
        assert status.status_code == 200
        body = status.json()
        assert body["run"]["id"] == run_id
        assert body["run"]["type"] == "strong_matches"
        assert body["run"]["status"] in ("running", "completed", "failed")


def test_runs_listed(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        client.post("/api/agent/run", headers=headers, json={"type": "strong_matches"})
        res = client.get("/api/agent/runs", headers=headers)
        assert res.status_code == 200
        assert isinstance(res.json()["runs"], list)
