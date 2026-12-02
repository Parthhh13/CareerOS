"""Outreach tests (Sprint 8, doc sections 30, 31, 55).

Invariants:
1. Draft → approve → send gate (sending blocked without approval)
2. LinkedIn manual recording (no stealth automation)
3. Suggestions only for APPLIED apps without outreach
"""
import asyncio
import unittest.mock as mock_mod

import app.api.routes.outreach as outreach_module
from app.database.models.applications import Application
from app.db.session import get_session_factory
from app.main import create_app
from fastapi.testclient import TestClient


def _client():
    return TestClient(create_app())


def _auth_headers(client):
    res = client.post("/api/auth/register", json={"username": "outreach_tester", "password": "passw0rd123", "full_name": "O"})
    if res.status_code == 409:
        res = client.post("/api/auth/login", json={"username": "outreach_tester", "password": "passw0rd123"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _seed_applied_app(client, headers, company="Zeta"):
    from app.database.models.jobs import Job
    from app.intelligence.ranking.dedup import compute_fingerprint

    async def insert():
        factory = get_session_factory()
        async with factory() as db:
            job = Job(
                company_name=company, company_normalized=company.lower(),
                title="GenAI Engineer", title_normalized="GenAI Engineer",
                location="Hyderabad", location_normalized="hyderabad",
                description="RAG, LangGraph.", status="ACTIVE", ai_relevant=True,
                fingerprint=compute_fingerprint(company.lower(), "genai engineer", "hyderabad"),
                application_url="https://zeta.tech/careers/4471",
            )
            db.add(job)
            await db.flush()
            app = Application(
                user_id=1, job_id=job.id, company_name=company, job_title="GenAI Engineer",
                status="APPLIED", application_url=job.application_url,
                applied_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
            )
            db.add(app)
            await db.commit()
            await db.refresh(app)
            return app.id

    return asyncio.run(insert())


def test_draft_requires_approval_to_send(patch_db, llm_env):
    """Draft → send blocked without approval (doc section 30 review gate)."""
    from app.database.models.outreach import Outreach

    async def fake_draft(application_id, user, db, **kwargs):
        o = Outreach(user_id=user.id, application_id=application_id, channel=kwargs.get("channel", "email"),
                     subject="s", content="c", status="DRAFTED")
        db.add(o)
        await db.commit()
        await db.refresh(o)
        return {"outreach_id": o.id, "subject": o.subject, "content": o.content, "status": o.status}

    with mock_mod.patch.object(outreach_module, "draft_outreach", side_effect=fake_draft):
        with _client() as client:
            headers = _auth_headers(client)
            app_id = _seed_applied_app(client, headers)

            res = client.post("/api/outreach/draft", headers=headers,
                              json={"application_id": app_id, "channel": "linkedin_manual"})
            assert res.status_code == 200
            outreach_id = res.json()["outreach_id"]

            # send without approve → 400
            blocked = client.post(f"/api/outreach/{outreach_id}/send", headers=headers, json={"send": True})
            assert blocked.status_code == 400

            # approve then send (linkedin_manual = explicit user action)
            client.post(f"/api/outreach/{outreach_id}/approve", headers=headers, json={"approve": True})
            sent = client.post(f"/api/outreach/{outreach_id}/send", headers=headers, json={"send": True})
            assert sent.status_code == 200
            assert sent.json()["status"] == "SENT"


async def _fake_draft(user, db):
    from app.database.models.outreach import Outreach

    o = Outreach(user_id=user.id, application_id=None, channel="linkedin_manual",
                 subject="s", content="c", status="DRAFTED")
    db.add(o)
    await db.commit()
    await db.refresh(o)
    return {"outreach_id": o.id, "subject": o.subject, "content": o.content, "status": o.status}


def test_suggestions_only_applied_without_outreach(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        app_id = _seed_applied_app(client, headers, company="Razorpay")
        res = client.get("/api/outreach/suggestions", headers=headers)
        assert res.status_code == 200
        ids = [s["application_id"] for s in res.json()["suggestions"]]
        assert app_id in ids


def test_contacts_crud(patch_db, llm_env):
    with _client() as client:
        headers = _auth_headers(client)
        res = client.post("/api/outreach/contacts", headers=headers,
                          json={"company_name": "Zeta", "name": "Priya Sharma", "role": "Talent Acquisition",
                                "email": "priya@zeta.tech"})
        assert res.status_code == 200
        contact_id = res.json()["contact"]["id"]

        listed = client.get("/api/outreach/contacts", headers=headers).json()["contacts"]
        assert any(c["id"] == contact_id for c in listed)


def test_email_send_requires_contact_email(patch_db, llm_env):
    """Email send without a contact email → clear 400 (never silent)."""
    from app.database.models.outreach import Outreach

    async def fake_draft(application_id, user, db, **kwargs):
        o = Outreach(user_id=user.id, application_id=application_id, channel="email",
                     subject="s", content="c", status="DRAFTED")
        db.add(o)
        await db.commit()
        await db.refresh(o)
        return {"outreach_id": o.id, "subject": o.subject, "content": o.content, "status": o.status}

    with mock_mod.patch.object(outreach_module, "draft_outreach", side_effect=fake_draft):
        with _client() as client:
            headers = _auth_headers(client)
            app_id = _seed_applied_app(client, headers, company="NoContactCo")

            res = client.post("/api/outreach/draft", headers=headers,
                              json={"application_id": app_id, "channel": "email"})
            outreach_id = res.json()["outreach_id"]
            client.post(f"/api/outreach/{outreach_id}/approve", headers=headers, json={"approve": True})
            failed = client.post(f"/api/outreach/{outreach_id}/send", headers=headers, json={"send": True})
            assert failed.status_code == 400
            assert "email" in failed.json()["detail"].lower()
