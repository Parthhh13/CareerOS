"""Applications API (doc sections 21, 29, 30, 46): prepare, review, approve, mark applied."""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.applications import Application, ApplicationAnswer
from app.database.models.jobs import Job
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.application.prepare import prepare_application

router = APIRouter(prefix="/applications", tags=["applications"])


class PrepareRequest(BaseModel):
    job_id: int
    force: bool = False


@router.post("/prepare")
async def prepare(
    req: PrepareRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Prepare (never submit) an application package for one job."""
    set_trace_id(new_trace_id())
    job = await db.get(Job, req.job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    result = await prepare_application(job, user.id, db, force=req.force)
    await audit.action(
        "APPLICATION_PREPARED", actor="user", user_id=user.id,
        parameters={"job_id": req.job_id}, results={"application_id": result.get("application_id")},
    )
    return result


@router.post("/prepare-top")
async def prepare_top(
    limit: int = 5,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Prepare applications for the top-scored jobs (doc section 21)."""
    set_trace_id(new_trace_id())
    rows = (
        await db.execute(
            select(Job)
            .outerjoin(Application, (Application.job_id == Job.id) & (Application.user_id == user.id))
            .outerjoin(
                __import__("app.database.models.intelligence", fromlist=["JobScore"]).JobScore,
                (__import__("app.database.models.intelligence", fromlist=["JobScore"]).JobScore.job_id == Job.id)
                & (__import__("app.database.models.intelligence", fromlist=["JobScore"]).JobScore.user_id == user.id),
            )
            .where(
                Job.status.in_(["NEW", "ACTIVE"]),
                Application.id.is_(None),
            )
            .order_by(
                __import__("app.database.models.intelligence", fromlist=["JobScore"]).JobScore.overall.desc().nullslast()
            )
            .limit(limit)
        )
    ).scalars().unique().all()

    results = []
    for job in rows:
        r = await prepare_application(job, user.id, db)
        results.append({
            "job_id": job.id,
            "company": job.company_name,
            "title": job.title[:50],
            "application_id": r.get("application_id"),
            "needs_input": r.get("needs_input"),
            "already_prepared": r.get("already_prepared", False),
        })
    total_needs = sum(1 for r in results if r.get("needs_input"))
    return {
        "prepared": len(results),
        "applications": results,
        "message": f"Prepared {len(results)} applications — {total_needs} need input. Nothing submitted.",
    }


@router.get("")
async def list_applications(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    query = select(Application).where(Application.user_id == user.id)
    if status:
        query = query.where(Application.status == status.upper())
    rows = (await db.execute(query.order_by(Application.updated_at.desc()))).scalars().all()
    return {
        "applications": [
            {
                "id": a.id, "job_id": a.job_id, "company": a.company_name, "title": a.job_title,
                "status": a.status, "application_url": a.application_url,
                "resume_version_id": a.resume_version_id,
                "applied_at": a.applied_at.isoformat() if a.applied_at else None,
                "followup_next_at": a.followup_next_at.isoformat() if a.followup_next_at else None,
                "notes": a.notes,
                "updated_at": a.updated_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.get("/summary")
async def summary(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    rows = (await db.execute(select(Application.status, __import__("sqlalchemy").func.count()).where(Application.user_id == user.id).group_by(Application.status))).all()
    by_status = dict(rows)
    now = datetime.now(UTC)
    week_ago = now - timedelta(days=7)
    applied_week = (
        await db.execute(
            select(__import__("sqlalchemy").func.count()).select_from(Application).where(
                Application.user_id == user.id,
                Application.applied_at >= week_ago,
            )
        )
    ).scalar()
    return {"by_status": by_status, "applied_this_week": applied_week}


@router.get("/{application_id}")
async def get_application(
    application_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    app = await db.get(Application, application_id)
    if app is None or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    answers = (
        await db.execute(select(ApplicationAnswer).where(ApplicationAnswer.application_id == application_id))
    ).scalars().all()
    return {
        "application": {
            "id": app.id, "job_id": app.job_id, "company": app.company_name, "title": app.job_title,
            "status": app.status, "application_url": app.application_url,
            "resume_version_id": app.resume_version_id, "manual_apply": app.manual_apply,
            "applied_at": app.applied_at.isoformat() if app.applied_at else None,
            "notes": app.notes,
        },
        "answers": [
            {"question": a.question, "answer": a.answer, "source": a.source,
             "confidence": a.confidence, "needs_input": a.needs_input}
            for a in answers
        ],
        "needs_input": sum(1 for a in answers if a.needs_input),
    }


class AnswerIn(BaseModel):
    question: str
    answer: str
    save_to_bank: bool = True


@router.post("/{application_id}/answer")
async def answer_question(
    application_id: int,
    req: AnswerIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Answer an unknown question — selected answer becomes persistent memory if approved (doc section 20)."""
    app = await db.get(Application, application_id)
    if app is None or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    row = (
        await db.execute(
            select(ApplicationAnswer).where(
                ApplicationAnswer.application_id == application_id,
                ApplicationAnswer.question == req.question,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Question not found")
    row.answer = req.answer
    row.source = "user"
    row.confidence = 100
    row.needs_input = False
    await db.commit()

    if req.save_to_bank:
        from app.database.models.career import AnswerBankItem

        bank = (
            await db.execute(
                select(AnswerBankItem).where(
                    AnswerBankItem.user_id == user.id,
                    AnswerBankItem.question == req.question,
                )
            )
        ).scalar_one_or_none()
        if bank is None:
            db.add(AnswerBankItem(user_id=user.id, question=req.question, answer=req.answer,
                                  source="user", confidence=100, verified=True))
            await db.commit()

    await audit.action("ANSWER_PROVIDED", actor="user", user_id=user.id,
                       parameters={"application_id": application_id, "question": req.question[:100]},
                       results={"saved_to_bank": req.save_to_bank})
    return {"answered": req.question[:60], "saved_to_bank": req.save_to_bank}


class ApproveRequest(BaseModel):
    approve: bool = True


@router.post("/{application_id}/approve")
async def approve(
    application_id: int,
    req: ApproveRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Human approval gate (doc section 21, 23): PREPARED -> APPROVED."""
    app = await db.get(Application, application_id)
    if app is None or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    approve = bool(req.approve if req else True)

    # gate: cannot approve with unanswered questions (doc section 20)
    needs = (
        await db.execute(
            select(__import__("sqlalchemy").func.count()).select_from(ApplicationAnswer).where(
                ApplicationAnswer.application_id == application_id,
                ApplicationAnswer.needs_input == True,
            )
        )
    ).scalar()
    if approve and needs > 0:
        raise HTTPException(400, f"{needs} question(s) still need your input — answer them before approving.")

    app.status = "APPROVED" if approve else "PREPARED"
    await db.commit()
    await audit.action("APPLICATION_APPROVED" if approve else "APPLICATION_UNAPPROVED",
                       actor="user", user_id=user.id, parameters={"application_id": application_id}, results={})
    return {"application_id": app.id, "status": app.status}


class AppliedRequest(BaseModel):
    applied: bool = True


@router.post("/{application_id}/mark-applied")
async def mark_applied(
    application_id: int,
    req: AppliedRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """User marks the application as submitted via the manual apply link (doc section 55)."""
    app = await db.get(Application, application_id)
    if app is None or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    applied = bool(req.applied if req else True)
    if applied:
        if app.status != "APPROVED":
            raise HTTPException(400, "Approve the application before marking it applied.")
        app.status = "APPLIED"
        app.applied_at = datetime.now(UTC)
        # follow-up policy (doc section 31): day 3, day 10, day 21
        app.followup_next_at = datetime.now(UTC) + timedelta(days=3)
        app.followup_count = 0
    else:
        app.status = "APPROVED"
        app.applied_at = None
        app.followup_next_at = None
    await db.commit()
    await audit.action("APPLICATION_MARKED_APPLIED" if applied else "APPLICATION_UNMARKED",
                       actor="user", user_id=user.id, parameters={"application_id": application_id}, results={})
    return {"application_id": app.id, "status": app.status,
            "followup_next_at": app.followup_next_at.isoformat() if app.followup_next_at else None,
            "application_url": app.application_url}
