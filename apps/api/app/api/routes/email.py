"""Email intelligence API (doc section 32) — process emails, update CRM."""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.outreach.email_intel import process_email

router = APIRouter(prefix="/email", tags=["email"])


class EmailIn(BaseModel):
    subject: str
    body: str
    company: str | None = None


@router.post("/process")
async def process(
    req: EmailIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Process one email: classify → match → update application/outreach status."""
    set_trace_id(new_trace_id())
    result = await process_email(user.id, req.subject, req.body, req.company, db)
    await audit.action(
        "EMAIL_PROCESSED", actor="user", user_id=user.id,
        parameters={"subject": req.subject[:150], "company": req.company},
        results={"category": result["category"], "matched": result["matched_application"],
                 "status_updated": result["status_updated"]},
    )
    return result


class BatchIn(BaseModel):
    emails: list[EmailIn]


@router.post("/process-batch")
async def process_batch(
    req: BatchIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Process multiple emails (e.g. from a connector sync)."""
    set_trace_id(new_trace_id())
    results = []
    for e in req.emails:
        r = await process_email(user.id, e.subject, e.body, e.company, db)
        results.append({"subject": e.subject[:80], **r})
    updated = sum(1 for r in results if r.get("status_updated"))
    await audit.action("EMAIL_BATCH_PROCESSED", actor="user", user_id=user.id,
                       parameters={"count": len(req.emails)}, results={"updated": updated})
    return {"processed": len(results), "status_updates": updated, "results": results}


@router.get("/recent-status-changes")
async def recent_changes(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    """Applications with recent status updates (last 7 days)."""
    from app.database.models.applications import Application

    cutoff = datetime.now(UTC) - timedelta(days=7)
    rows = (
        await db.execute(
            select(Application).where(
                Application.user_id == user.id,
                Application.updated_at >= cutoff,
                Application.status.notin_(["PREPARED"]),
            ).order_by(Application.updated_at.desc())
        )
    ).scalars().all()
    return {
        "recent": [
            {"id": a.id, "company": a.company_name, "title": a.job_title[:50],
             "status": a.status, "updated_at": a.updated_at.isoformat()}
            for a in rows
        ]
    }
