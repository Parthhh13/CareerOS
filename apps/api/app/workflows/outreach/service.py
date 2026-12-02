"""Outreach service (doc sections 30, 31) — draft, review, send, follow-up.

LinkedIn is NOT automated through stealth/prohibited methods (doc sections 30, 55):
the system discovers, researches, drafts, queues, reminds, tracks — sending is
through permitted mechanisms (email) or explicit user action (manual LinkedIn).
"""
import re

from app.core.logging import get_logger
from app.core.models import LLMClient, ModelRouter
from app.database.models.applications import Application
from app.database.models.outreach import Contact, Outreach
from app.database.models.user import User
from app.intelligence.embeddings.service import search_evidence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

PROMPT_VERSION = "v1"


async def draft_outreach(
    application_id: int,
    user: User,
    db: AsyncSession,
    channel: str = "email",
    tone: str = "confident",
    force: bool = False,
) -> dict:
    """Draft a personalized outreach message for an application (human review next)."""
    app = await db.get(Application, application_id)
    if app is None or app.user_id != user.id:
        return {"error": "Application not found"}

    if not force:
        existing = (
            await db.execute(
                select(Outreach).where(
                    Outreach.user_id == user.id,
                    Outreach.application_id == application_id,
                    Outreach.channel == channel,
                    Outreach.tone == tone,
                    Outreach.status == "DRAFTED",
                )
            )
        ).scalars().first()
        if existing:
            return {
                "outreach_id": existing.id,
                "subject": existing.subject,
                "content": existing.content,
                "status": existing.status,
                "message": "Draft already exists — review and approve it.",
            }

    # evidence-grounded strengths (doc section 7)
    evidence_items = await search_evidence(
        user.id, f"{app.job_title}. Production AI"[:300], db, limit=4
    )
    strengths = "; ".join(f"{e.get('skill')}: {e.get('evidence', '')[:90]}" for e in evidence_items[:3])

    # contact if known
    contact = (
        await db.execute(
            select(Contact).where(
                Contact.user_id == user.id,
                Contact.company_normalized == app.company_name.lower(),
            )
        )
    ).scalars().first()

    greeting_name = contact.name.split()[0] if contact and contact.name else "Hiring Team"
    specific = (
        f"I recently applied for the {app.job_title} role at {app.company_name}"
        if channel != "followup"
        else f"Following up on my {app.job_title} application at {app.company_name}"
    )

    prompt = (
        f"Write a SHORT, {tone} outreach {channel} message (max 110 words) for a job application follow-up. "
        "Rules: concise, personalized, professional, NOT desperate, truthful, role-specific. "
        "No generic openings. Use ONLY the evidence below — never invent. "
        "If evidence mentions a naming restriction, obey it.\n\n"
        f"CONTEXT: {specific}.\n"
        f"GREETING: {greeting_name}\n"
        f"CANDIDATE'S VERIFIED STRENGTHS:\n{strengths or '(none retrieved)'}\n\n"
        "Return ONLY valid JSON: {\"subject\": \"...\", \"content\": \"...\"}"
    )

    client = LLMClient(ModelRouter().chat_config)
    raw = await client.chat([{"role": "user", "content": prompt}], temperature=0.3)
    import json

    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        data = json.loads(match.group(0)) if match else {"subject": f"{app.job_title} application", "content": raw}

    outreach = Outreach(
        user_id=user.id,
        application_id=application_id,
        contact_id=contact.id if contact else None,
        channel=channel,
        subject=data.get("subject"),
        content=data.get("content", ""),
        tone=tone,
        status="DRAFTED",
        prompt_version=PROMPT_VERSION,
    )
    db.add(outreach)
    await db.commit()
    await db.refresh(outreach)
    log.info("outreach_drafted", outreach_id=outreach.id, application_id=application_id)
    return {
        "outreach_id": outreach.id,
        "subject": outreach.subject,
        "content": outreach.content,
        "status": outreach.status,
        "channel": outreach.channel,
        "contact": {"name": contact.name, "email": contact.email} if contact else None,
        "message": "Draft ready — review, edit, then approve to send.",
    }


async def suggest_contacts(user_id: int, db: AsyncSession, limit: int = 8) -> dict:
    """Applications where outreach makes sense (doc section 30) — APPLIED apps w/o outreach."""
    rows = (
        await db.execute(
            select(Application)
            .outerjoin(Outreach, (Outreach.application_id == Application.id) & (Outreach.user_id == user_id))
            .where(
                Application.user_id == user_id,
                Application.status.in_(["APPLIED", "SCREENING"]),
                Outreach.id.is_(None),
            )
            .order_by(Application.applied_at.desc().nullslast())
            .limit(limit)
        )
    ).scalars().unique().all()
    return {
        "suggestions": [
            {
                "application_id": a.id,
                "company": a.company_name,
                "title": a.job_title[:50],
                "applied_at": a.applied_at.isoformat() if a.applied_at else None,
                "status": a.status,
            }
            for a in rows
        ],
        "message": f"{len(rows)} applications where recruiter outreach makes sense.",
    }
