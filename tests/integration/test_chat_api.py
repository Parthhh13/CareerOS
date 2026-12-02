"""Chat route tests — LLM-mocked + LLM-down behavior (doc section 45)."""
from unittest.mock import AsyncMock, patch

from app.main import create_app
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client):
    res = client.post("/api/auth/register", json={"username": "chat_tester", "password": "passw0rd123", "full_name": "T"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": "chat_tester", "password": "passw0rd123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_health(patch_db, llm_env):
    with _client() as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["llm_configured"] is True


def test_summary(patch_db):
    with _client() as client:
        res = client.get("/api/summary")
        assert res.status_code == 200
        body = res.json()
        assert body["jobs"]["new"] == 0
        assert body["resume"]["versions"] == 0


def test_tools_endpoint(patch_db):
    with _client() as client:
        res = client.get("/api/tools")
        assert res.status_code == 200
        tools = res.json()["tools"]
        assert isinstance(tools, list)


def test_chat_requires_auth(patch_db, llm_env):
    with _client() as client:
        res = client.post("/api/chat", json={"message": "hi", "conversation_id": "c0"})
        assert res.status_code == 401


def test_chat_llm_unconfigured_graceful(patch_db, monkeypatch):
    """LLM not configured -> chat still works via deterministic intents; greeting fine."""
    monkeypatch.setenv("LLM_API_KEY", "change-me")
    from app.core.config import get_settings

    get_settings.cache_clear()
    with _client() as client:
        headers = _auth_headers(client)
        res = client.post("/api/chat", headers=headers, json={"message": "hi", "conversation_id": "c1"})
        assert res.status_code == 200
        body = res.json()
        assert body["llm"] == "unconfigured"
        assert body["reply"]  # deterministic reply present, never silent
    get_settings.cache_clear()


def test_chat_llm_down_structured_error(patch_db, llm_env):
    """LLM endpoint down -> deterministic intents still work; free-form degrades gracefully."""
    with patch("app.domain.chat_service.LLMClient") as MockClient:
        MockClient.return_value.chat = AsyncMock(side_effect=RuntimeError("connection refused"))
        with _client() as client:
            headers = _auth_headers(client)
            # deterministic intent works even with LLM down
            res = client.post("/api/chat", headers=headers, json={"message": "what are my strong matches", "conversation_id": "c2"})
            assert res.status_code == 200
            body = res.json()
            assert body["intent"] == "STRONG_MATCHES"
            assert body["reply"]  # never silent


def test_chat_llm_ok_roundtrip(patch_db, llm_env):
    with patch("app.domain.chat_service.LLMClient") as MockClient:
        MockClient.return_value.chat = AsyncMock(return_value="Hello! How can I help?")
        with _client() as client:
            headers = _auth_headers(client)
            res = client.post("/api/chat", headers=headers, json={"message": "hello", "conversation_id": "c3"})
            assert res.status_code == 200
            body = res.json()
            assert body["llm"] == "ok"
            assert body["reply"] == "Hello! How can I help?"  # type: ignore[comparison-overlap]


def test_chat_writes_audit(patch_db, llm_env):
    """Every chat turn writes an audit row (doc section 36)."""
    import sqlite3

    with patch("app.domain.chat_service.LLMClient") as MockClient:
        MockClient.return_value.chat = AsyncMock(return_value="ok")
        with _client() as client:
            headers = _auth_headers(client)
            client.post("/api/chat", headers=headers, json={"message": "audit me", "conversation_id": "c4"})

    dbfile = patch_db
    with sqlite3.connect(dbfile) as conn:
        (count,) = conn.execute("SELECT COUNT(*) FROM audit_logs WHERE action = 'CHAT_TURN'").fetchone()
    assert count >= 1
