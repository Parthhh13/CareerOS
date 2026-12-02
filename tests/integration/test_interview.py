"""Interview agent tests (Sprint 10, doc section 33) — mock answer feedback lifecycle."""
import asyncio
import unittest.mock as mock_mod

import app.api.routes.interview as interview_module
from app.database.models.interview import InterviewPrep, InterviewQuestion
from app.db.session import get_session_factory
from app.main import create_app
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client):
    res = client.post("/api/auth/register", json={"username": "iv_tester", "password": "passw0rd123", "full_name": "I"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": "iv_tester", "password": "passw0rd123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _seed_prep():
    async def insert():
        factory = get_session_factory()
        async with factory() as db:
            prep = InterviewPrep(user_id=1, application_id=1, interview_type="technical")
            db.add(prep)
            await db.flush()
            q = InterviewQuestion(prep_id=prep.id, question_type="jd",
                                  question="Explain your RAG experience", topic="RAG",
                                  answer_hint="cite production RAG evidence")
            db.add(q)
            await db.commit()
            await db.refresh(prep)
            await db.refresh(q)
            return prep.id, q.id

    return asyncio.run(insert())


def test_mock_answer_feedback(patch_db, llm_env):
    import app.core.models as models_module

    with mock_mod.patch.object(models_module, "LLMClient") as MockClient:
        MockClient.return_value.chat = mock_mod.AsyncMock(return_value="Strong answer — cite a metric next time.")
        with _client() as client:
            headers = _auth_headers(client)
            prep_id, q_id = _seed_prep()

            res = client.post("/api/interview/mock-answer", headers=headers,
                              json={"question_id": q_id, "answer": "I built production RAG pipelines with citations."})
            assert res.status_code == 200
            assert "feedback" in res.json()
            assert res.json()["question"]


def test_mock_answer_404_unknown_question(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        res = client.post("/api/interview/mock-answer", headers=headers,
                          json={"question_id": 99999, "answer": "x"})
        assert res.status_code == 404


def test_story_endpoint(patch_db, llm_env):
    with mock_mod.patch.object(interview_module, "generate_story") as mock_story:
        async def fake(topic, user, db):
            return {"story": {"topic": topic, "situation": "s", "task": "t", "action": "a", "result": "r"}}

        mock_story.side_effect = fake
        with _client() as client:
            headers = _auth_headers(client)
            res = client.post("/api/interview/story", headers=headers, json={"topic": "leading a team"})
            assert res.status_code == 200
            story = res.json()["story"]
            assert story["situation"] == "s"


def test_questions_endpoint(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        prep_id, _ = _seed_prep()
        res = client.get(f"/api/interview/questions/{prep_id}", headers=headers)
        assert res.status_code == 200
        qs = res.json()["questions"]
        assert any("RAG" in q["question"] for q in qs)
