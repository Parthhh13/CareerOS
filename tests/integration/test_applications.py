"""Application preparation tests (Sprint 7, doc sections 20, 21, 46).

Invariants:
1. "Prepare but don't submit" → nothing auto-submits
2. Unknown answer → needs_input, never guessed
3. Already prepared → duplicate blocked
4. Approval gate blocks with unanswered questions
"""

from app.main import create_app
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client):
    res = client.post("/api/auth/register", json={"username": "app_tester", "password": "passw0rd123", "full_name": "A"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": "app_tester", "password": "passw0rd123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _seed_job(client, headers):
    import asyncio

    from app.database.models.jobs import Job
    from app.db.session import get_session_factory
    from app.intelligence.ranking.dedup import compute_fingerprint

    async def insert():
        factory = get_session_factory()
        async with factory() as db:
            job = Job(
                company_name="American Express", company_normalized="american express",
                title="AI Engineer", title_normalized="AI Engineer",
                location="Gurugram", location_normalized="gurgaon",
                description="Production LLM systems. Python, RAG required.",
                status="NEW", ai_relevant=True,
                fingerprint=compute_fingerprint("american express", "ai engineer", "gurgaon"),
                application_url="https://careers.amex.com/ai-18472",
            )
            db.add(job)
            await db.commit()
            await db.refresh(job)
            return job.id

    return asyncio.run(insert())


def test_prepare_creates_package_no_submission(patch_db, llm_env):
    """Prepare ≠ submit: package created, status PREPARED, nothing sent."""
    with _client() as client:
        headers = _auth_headers(client)
        job_id = _seed_job(client, headers)
        res = client.post("/api/applications/prepare", headers=headers, json={"job_id": job_id})
        assert res.status_code == 200
        body = res.json()
        assert body["already_prepared"] is False
        assert body["status"] == "PREPARED"
        assert "Nothing submitted" in body["message"]


def test_unknown_answers_flagged_never_guessed(patch_db, llm_env):
    """Confidence gate: unmatched questions → needs_input, answer null (doc section 20)."""
    with _client() as client:
        headers = _auth_headers(client)
        job_id = _seed_job(client, headers)
        res = client.post("/api/applications/prepare", headers=headers, json={"job_id": job_id})
        app_id = res.json()["application_id"]

        detail = client.get(f"/api/applications/{app_id}", headers=headers).json()
        assert detail["needs_input"] > 0
        for a in detail["answers"]:
            if a["needs_input"]:
                assert a["answer"] is None
                assert a["confidence"] == 0


def test_duplicate_prepare_blocked(patch_db, llm_env):
    """Second prepare → already_prepared, no duplicate (doc section 46)."""
    with _client() as client:
        headers = _auth_headers(client)
        job_id = _seed_job(client, headers)
        first = client.post("/api/applications/prepare", headers=headers, json={"job_id": job_id}).json()
        second = client.post("/api/applications/prepare", headers=headers, json={"job_id": job_id}).json()
        assert second["already_prepared"] is True
        assert second["application_id"] == first["application_id"]


def test_answer_then_approve_then_mark_applied(patch_db, llm_env):
    """Full manual flow: answer unknowns → approve → mark applied (doc section 55)."""
    with _client() as client:
        headers = _auth_headers(client)
        job_id = _seed_job(client, headers)
        prepared = client.post("/api/applications/prepare", headers=headers, json={"job_id": job_id}).json()
        app_id = prepared["application_id"]

        # approval blocked with unanswered questions (doc section 20/21)
        blocked = client.post(f"/api/applications/{app_id}/approve", headers=headers, json={"approve": True})
        assert blocked.status_code == 400

        # answer all unknowns
        detail = client.get(f"/api/applications/{app_id}", headers=headers).json()
        for a in detail["answers"]:
            if a["needs_input"]:
                res = client.post(
                    f"/api/applications/{app_id}/answer",
                    headers=headers,
                    json={"question": a["question"], "answer": "Test answer", "save_to_bank": True},
                )
                assert res.status_code == 200

        # now approval passes
        approved = client.post(f"/api/applications/{app_id}/approve", headers=headers, json={"approve": True})
        assert approved.status_code == 200
        assert approved.json()["status"] == "APPROVED"

        # mark applied (manual apply via link — doc section 55)
        applied = client.post(f"/api/applications/{app_id}/mark-applied", headers=headers, json={"applied": True})
        assert applied.status_code == 200
        assert applied.json()["status"] == "APPLIED"
        assert applied.json()["application_url"]


def test_answer_saved_to_bank(patch_db, llm_env):
    """Approved answer becomes persistent memory for future applications (doc section 20)."""
    with _client() as client:
        headers = _auth_headers(client)
        job_id = _seed_job(client, headers)
        prepared = client.post("/api/applications/prepare", headers=headers, json={"job_id": job_id}).json()
        app_id = prepared["application_id"]

        detail = client.get(f"/api/applications/{app_id}", headers=headers).json()
        unknown = next(a for a in detail["answers"] if a["needs_input"])
        client.post(
            f"/api/applications/{app_id}/answer",
            headers=headers,
            json={"question": unknown["question"], "answer": "Banked answer", "save_to_bank": True},
        )

        # second application reuses the banked answer
        job2 = job_id  # force new prepare
        forced = client.post("/api/applications/prepare", headers=headers, json={"job_id": job2, "force": True}).json()
        detail2 = client.get(f"/api/applications/{forced['application_id']}", headers=headers).json()
        matched = next(a for a in detail2["answers"] if a["question"] == unknown["question"])
        assert matched["answer"] == "Banked answer"
        assert matched["source"] == "answer_bank"
