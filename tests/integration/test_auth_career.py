"""Auth + per-user isolation tests (Sprint 2)."""
from unittest.mock import AsyncMock, patch

from app.main import create_app
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client, username="testuser", password="testpass123"):
    res = client.post("/api/auth/register", json={"username": username, "password": password, "full_name": "Test"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": username, "password": password})
    body = res.json()
    return {"Authorization": f"Bearer {body['token']}"}, body["user_id"]


def test_register_and_me(patch_db, llm_env):
    with _client() as client:
        res = client.post("/api/auth/register", json={"username": "alice", "password": "secret123", "full_name": "Alice"})
        assert res.status_code in (200, 201)
        body = res.json()
        assert body["username"] == "alice"
        assert "token" in body

        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
        assert me.status_code == 200
        assert me.json()["username"] == "alice"


def test_login_bad_credentials(patch_db, llm_env):
    with _client() as client:
        client.post("/api/auth/register", json={"username": "bob", "password": "secret123"})
        res = client.post("/api/auth/login", json={"username": "bob", "password": "wrongpass"})
        assert res.status_code == 401


def test_duplicate_username_409(patch_db, llm_env):
    with _client() as client:
        client.post("/api/auth/register", json={"username": "carol", "password": "secret123"})
        res = client.post("/api/auth/register", json={"username": "carol", "password": "other123"})
        assert res.status_code == 409


def test_career_requires_auth(patch_db, llm_env):
    with _client() as client:
        res = client.get("/api/career/evidence")
        assert res.status_code == 401
        res = client.get("/api/career/evidence", headers={"Authorization": "Bearer garbage"})
        assert res.status_code == 401


def test_per_user_isolation(patch_db, llm_env):
    """User A's evidence is invisible to user B — core privacy invariant."""
    with _client() as client:
        headers_a, _ = _auth_headers(client, "usera", "passw0rd123")
        headers_b, _ = _auth_headers(client, "userb", "passw0rd123")

        res = client.post(
            "/api/career/evidence",
            headers=headers_a,
            json={"skill": "RAG", "evidence": "Built retrieval-augmented generation systems", "verified": True},
        )
        assert res.status_code in (200, 201)
        ev_a = res.json()["evidence"]

        list_b = client.get("/api/career/evidence", headers=headers_b).json()["evidence"]
        assert all(e["id"] != ev_a["id"] for e in list_b)

        # B cannot read A's evidence by id
        cross = client.get(f"/api/career/evidence/{ev_a['id']}", headers=headers_b)
        assert cross.status_code == 404


def test_crud_roundtrip(patch_db, llm_env):
    with _client() as client:
        headers, _ = _auth_headers(client, "cruduser", "passw0rd123")

        res = client.post("/api/career/experience", headers=headers, json={"employer": "DRDO", "title": "AI Engineer", "is_current": True})
        assert res.status_code in (200, 201)
        exp = res.json()["experience"]

        res = client.put(
            f"/api/career/experience/{exp['id']}",
            headers=headers,
            json={"employer": "DRDO", "title": "Senior AI Engineer", "is_current": True},
        )
        assert res.json()["experience"]["title"] == "Senior AI Engineer"

        res = client.delete(f"/api/career/experience/{exp['id']}", headers=headers)
        assert res.json()["deleted"] == exp["id"]

        res = client.get(f"/api/career/experience/{exp['id']}", headers=headers)
        assert res.status_code == 404


def test_profile_upsert(patch_db, llm_env):
    with _client() as client:
        headers, _ = _auth_headers(client, "profileuser", "passw0rd123")
        res = client.put(
            "/api/career/profile",
            headers=headers,
            json={
                "name": "Parth",
                "current_role": "AI Engineer",
                "profile": {"target_roles": ["AI Engineer", "GenAI Engineer"], "salary_min": 15},
            },
        )
        assert res.status_code == 200
        got = client.get("/api/career/profile", headers=headers).json()["profile"]
        assert got["name"] == "Parth"
        assert got["profile"]["salary_min"] == 15


def test_chat_scoped_to_user(patch_db, llm_env):
    with patch("app.domain.chat_service.LLMClient") as MockClient:
        MockClient.return_value.chat = AsyncMock(return_value="hi there")
        with _client() as client:
            headers, _ = _auth_headers(client, "chatuser", "passw0rd123")
            res = client.post("/api/chat", headers=headers, json={"message": "hello", "conversation_id": "u1"})
            assert res.status_code == 200
            assert res.json()["llm"] == "ok"
