"""Email intelligence tests (Sprint 9, doc section 32).

Invariants:
1. Classification maps to the right categories
2. Emails update application status (interview/rejection/offer)
3. Unmatched emails don't touch applications
"""
import asyncio

from app.database.models.applications import Application
from app.database.models.jobs import Job
from app.db.session import get_session_factory
from app.intelligence.ranking.dedup import compute_fingerprint
from app.main import create_app
from app.workflows.outreach.email_intel import classify_email, match_application
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client):
    res = client.post("/api/auth/register", json={"username": "email_tester", "password": "passw0rd123", "full_name": "E"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": "email_tester", "password": "passw0rd123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_classify_interview():
    r = classify_email("You're invited to interview", "We would like to schedule an interview with our team panel")
    assert r["category"] == "INTERVIEW"


def test_classify_rejection():
    r = classify_email("Your application", "Unfortunately we regret to inform you that we decided not to move forward")
    assert r["category"] == "REJECTION"


def test_classify_confirmation():
    r = classify_email("Application received", "Thank you for applying. We've received your application.")
    assert r["category"] == "APPLICATION_CONFIRMATION"


def test_classify_offer():
    r = classify_email("Offer letter", "We are pleased to extend an offer with the compensation package attached")
    assert r["category"] == "OFFER"


def test_classify_assessment():
    r = classify_email("Next step", "Please complete the coding challenge on hackerrank - test link attached")
    assert r["category"] == "ASSESSMENT"


def test_match_by_company():
    apps = [Application(id=1, company_name="American Express", job_title="AI Engineer")]
    assert match_application("Update on your application", "American Express update", None, apps).id == 1
    assert match_application("Random", "nothing relevant here", None, apps) is None


def _seed_applied_app(company="Microsoft"):
    async def insert():
        factory = get_session_factory()
        async with factory() as db:
            job = Job(
                company_name=company, company_normalized=company.lower(),
                title="Applied AI Engineer", title_normalized="Applied AI Engineer",
                location="Bangalore", location_normalized="bangalore",
                description="AI engineering.", status="ACTIVE", ai_relevant=True,
                fingerprint=compute_fingerprint(company.lower(), "applied ai engineer", "bangalore"),
            )
            db.add(job)
            await db.flush()
            app = Application(user_id=1, job_id=job.id, company_name=company,
                              job_title="Applied AI Engineer", status="APPLIED")
            db.add(app)
            await db.commit()
            await db.refresh(app)
            return app.id

    return asyncio.run(insert())


def test_process_email_updates_status_to_interview(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        app_id = _seed_applied_app("Innovaccer")
        res = client.post("/api/email/process", headers=headers, json={
            "subject": "Interview invitation",
            "body": "We would like to invite you to interview with our team panel.",
            "company": "Innovaccer",
        })
        assert res.status_code == 200
        body = res.json()
        assert body["category"] == "INTERVIEW"
        assert body["matched_application"] == app_id
        assert body["status_updated"] == "INTERVIEW"


def test_process_rejection_updates_status(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        app_id = _seed_applied_app("Fractal")
        res = client.post("/api/email/process", headers=headers, json={
            "subject": "Update on your application",
            "body": "Unfortunately, we regret to inform you that we will not be progressing with your application.",
            "company": "Fractal Analytics",
        })
        body = res.json()
        assert body["status_updated"] == "REJECTED"


def test_unmatched_email_touches_nothing(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        res = client.post("/api/email/process", headers=headers, json={
            "subject": "Newsletter",
            "body": "Weekly tech news digest.",
            "company": "UnknownCompany",
        })
        body = res.json()
        assert body["matched_application"] is None
        assert body["status_updated"] is None
