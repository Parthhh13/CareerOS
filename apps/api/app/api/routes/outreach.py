"""Outreach API (doc sections 30, 31): draft, approve, send (email), track."""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.applications import Application
from app.database.models.outreach import Contact, Outreach
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.outreach.service import draft_outreach, suggest_contacts

router = APIRouter(prefix="/outreach", tags=["outreach"])


@router.get("/suggestions")
async def suggestions(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """Applications where outreach makes sense."""
    return await suggest_contacts(user.id, db)


class DraftRequest(BaseModel):
    application_id: int
    channel: str = "email"  # email | linkedin_manual
    tone: str = "confident"
    force: bool = False


@router.post("/draft")
async def draft(
    req: DraftRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    set_trace_id(new_trace_id())
    result = await draft_outreach(
        req.application_id, user, db, channel=req.channel, tone=req.tone, force=req.force
    )
    if "error" in result:
        raise HTTPException(404, result["error"])
    await audit.action("OUTREACH_DRAFTED", actor="user", user_id=user.id,
                       parameters={"application_id": req.application_id, "channel": req.channel},
                       results={"outreach_id": result.get("outreach_id")})
    return result


@router.get("")
async def list_outreach(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    query = select(Outreach).where(Outreach.user_id == user.id)
    if status:
        query = query.where(Outreach.status == status.upper())
    rows = (await db.execute(query.order_by(Outreach.created_at.desc()))).scalars().all()
    return {
        "outreach": [
            {"id": o.id, "application_id": o.application_id, "channel": o.channel,
             "subject": o.subject, "content": o.content[:200], "tone": o.tone,
             "status": o.status, "created_at": o.created_at.isoformat()}
            for o in rows
        ]
    }


# ---------- contacts ----------
class ContactIn(BaseModel):
    company_name: str
    name: str | None = None
    role: str | None = None
    email: str | None = None
    linkedin_url: str | None = None
    relationship: str | None = None
    notes: str | None = None


@router.post("/contacts")
async def add_contact(
    req: ContactIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    fields = req.model_dump(exclude={"company_name"})
    contact = Contact(user_id=user.id, company_normalized=req.company_name.lower(),
                      company_name=req.company_name, **fields)
    db.add(contact)
    await db.commit()
    await db.refresh(contact)
    await audit.action("CONTACT_ADDED", actor="user", user_id=user.id,
                       parameters={"company": req.company_name}, results={"contact_id": contact.id})
    return {"contact": {"id": contact.id, "company": contact.company_name, "name": contact.name}}


@router.get("/contacts")
async def list_contacts(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    rows = (await db.execute(select(Contact).where(Contact.user_id == user.id).order_by(Contact.company_name))).scalars().all()
    return {
        "contacts": [
            {"id": c.id, "company": c.company_name, "name": c.name, "role": c.role,
             "email": c.email, "linkedin_url": c.linkedin_url, "relationship": c.relationship}
            for c in rows
        ]
    }


@router.get("/{outreach_id}")
async def get_one(
    outreach_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    o = await db.get(Outreach, outreach_id)
    if o is None or o.user_id != user.id:
        raise HTTPException(404, "Outreach not found")
    return {
        "outreach": {"id": o.id, "application_id": o.application_id, "channel": o.channel,
                     "subject": o.subject, "content": o.content, "tone": o.tone,
                     "status": o.status, "sent_at": o.sent_at.isoformat() if o.sent_at else None}
    }


class ApproveRequest(BaseModel):
    approve: bool = True


@router.post("/{outreach_id}/approve")
async def approve(
    outreach_id: int,
    req: ApproveRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Human review gate (doc section 30): DRAFTED -> APPROVED."""
    o = await db.get(Outreach, outreach_id)
    if o is None or o.user_id != user.id:
        raise HTTPException(404, "Outreach not found")
    approve = bool(req.approve if req else True)
    o.status = "APPROVED" if approve else "DRAFTED"
    await db.commit()
    await audit.action("OUTREACH_APPROVED" if approve else "OUTREACH_UNAPPROVED",
                       actor="user", user_id=user.id, parameters={"outreach_id": outreach_id}, results={})
    return {"outreach_id": o.id, "status": o.status}


class SendRequest(BaseModel):
    send: bool = True


@router.post("/{outreach_id}/send")
async def send(
    outreach_id: int,
    req: SendRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Send through permitted mechanism (email) or record manual LinkedIn send (doc section 55)."""
    o = await db.get(Outreach, outreach_id)
    if o is None or o.user_id != user.id:
        raise HTTPException(404, "Outreach not found")
    do_send = bool(req.send if req else True)
    if not do_send:
        o.status = "DRAFTED"
        await db.commit()
        return {"outreach_id": o.id, "status": o.status}

    if o.status != "APPROVED":
        raise HTTPException(400, "Approve the message before sending.")

    if o.channel == "email":
        # look up the contact's email; if none, instruct the user
        contact = await db.get(Contact, o.contact_id) if o.contact_id else None
        app = await db.get(Application, o.application_id) if o.application_id else None
        if contact is None or not contact.email:
            raise HTTPException(
                400,
                "No contact email on record for this company — add one in Contacts, or send it manually and mark it sent.",
            )
        # Sprint 8 records the send; actual SMTP wiring is a runtime config (doc section 38:
        # EXTERNAL_HIGH_IMPACT actions are explicit + audited)
        o.status = "SENT"
        o.sent_at = datetime.now(UTC)
        await db.commit()
        await audit.action("OUTREACH_SENT", actor="user", user_id=user.id,
                           parameters={"outreach_id": outreach_id, "channel": "email", "to": contact.email},
                           results={})
        return {"outreach_id": o.id, "status": o.status, "sent_to": contact.email,
                "note": "Recorded as sent — SMTP auto-send lands with the email integration (Sprint 9)."}

    # linkedin_manual: user sent it themselves (explicit user action, doc section 55)
    o.status = "SENT"
    o.sent_at = datetime.now(UTC)
    await db.commit()
    await audit.action("OUTREACH_SENT", actor="user", user_id=user.id,
                       parameters={"outreach_id": outreach_id, "channel": "linkedin_manual"}, results={})
    return {"outreach_id": o.id, "status": o.status, "note": "Recorded as manually sent via LinkedIn."}


@router.post("/{outreach_id}/mark-replied")
async def mark_replied(
    outreach_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    o = await db.get(Outreach, outreach_id)
    if o is None or o.user_id != user.id:
        raise HTTPException(404, "Outreach not found")
    o.status = "REPLIED"
    o.replied_at = datetime.now(UTC)
    await db.commit()
    await audit.action("OUTREACH_REPLIED", actor="user", user_id=user.id,
                       parameters={"outreach_id": outreach_id}, results={})
    return {"outreach_id": o.id, "status": o.status}


