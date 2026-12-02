"""Jobs API (doc sections 20, 41): list, get, discover, summary."""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.intelligence import JobScore
from app.database.models.jobs import Job, JobSource
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.job_search.discovery import run_discovery

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(
    keyword: str | None = None,
    location: str | None = None,
    source: str | None = None,
    status: str | None = None,
    posted_within_days: int | None = None,
    ai_only: bool = True,
    max_yoe: float | None = None,
    sort: str = "posted",
    page: int = 1,
    page_size: int = 25,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Job feed with filters. Defaults: AI-relevant only, experience ceiling 3.

    ai_only=false shows everything (incl. NOT_AI/YOE_HIGH) for manual review.
    """
    query = select(Job)
    if ai_only:
        query = query.where(Job.ai_relevant == True)
        query = query.where(Job.status.notin_(["NOT_AI", "YOE_HIGH"]))
        if max_yoe is None:
            from sqlalchemy import or_

            query = query.where(or_(Job.yoe_required.is_(None), Job.yoe_required <= 3.0))
    if max_yoe is not None:
        query = query.where(Job.yoe_required <= max_yoe)
    if keyword:
        kw = f"%{keyword.lower()}%"
        query = query.where(
            func.lower(Job.title).like(kw) | func.lower(Job.company_name).like(kw) |
            func.lower(Job.description).like(kw)
        )
    if location:
        query = query.where(Job.location_normalized == location.lower())
    if status:
        query = query.where(Job.status == status.upper())
    if posted_within_days:
        cutoff = datetime.now(UTC) - timedelta(days=posted_within_days)
        query = query.where(Job.posted_at >= cutoff)
    if source:
        query = query.join(JobSource).where(JobSource.source == source)

    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar()
    rows = (
        await db.execute(
            query.order_by(Job.posted_at.desc().nullslast(), Job.first_discovered_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    # attach fit scores (Sprint 4) — sorted by fit when sort=fit
    scores = {}
    if rows:
        score_rows = (
            await db.execute(
                select(JobScore).where(
                    JobScore.user_id == user.id,
                    JobScore.job_id.in_([j.id for j in rows]),
                )
            )
        ).scalars().all()
        scores = {s.job_id: s.overall for s in score_rows}

    jobs_out = [_job_dict(j) for j in rows]
    for job_out in jobs_out:
        job_out["fit_score"] = scores.get(job_out["id"])
    if sort == "fit":
        jobs_out.sort(key=lambda x: (x["fit_score"] is not None, x["fit_score"] or 0), reverse=True)

    return {"jobs": jobs_out, "total": total, "page": page, "page_size": page_size}


@router.get("/summary")
async def jobs_summary(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """Real dashboard counts — AI-relevant, applicable jobs only."""
    from sqlalchemy import or_

    now = datetime.now(UTC)
    total = (
        await db.execute(
            select(func.count()).select_from(Job).where(
                Job.ai_relevant == True,
                Job.status.notin_(["NOT_AI", "YOE_HIGH"]),
                or_(Job.yoe_required.is_(None), Job.yoe_required <= 3.0),
            )
        )
    ).scalar()
    new_week = (
        await db.execute(
            select(func.count()).select_from(Job).where(
                Job.status == "NEW",
                Job.ai_relevant == True,
            )
        )
    ).scalar()
    by_status = dict(
        (await db.execute(
            select(Job.status, func.count()).where(Job.ai_relevant == True).group_by(Job.status)
        )).all()
    )
    return {"jobs": {"total": total, "new": new_week}, "by_status": by_status}


@router.get("/{job_id}")
async def get_job(
    job_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    sources = (
        await db.execute(select(JobSource).where(JobSource.job_id == job_id))
    ).scalars().all()
    out = _job_dict(job)
    out["sources"] = [{"source": s.source, "url": s.url, "source_job_id": s.source_job_id} for s in sources]
    return {"job": out}


class DiscoverRequest(BaseModel):
    companies: list[str] | None = None
    use_mock: bool = False


@router.post("/discover")
async def discover(
    req: DiscoverRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Manual discovery run — same pipeline as the daily scheduler."""
    set_trace_id(new_trace_id())
    stats = await run_discovery(company_names=req.companies, use_mock=req.use_mock)
    await audit.action(
        action="DISCOVERY_RUN",
        actor="user",
        reason="Manual discovery via API",
        parameters={"companies": req.companies, "use_mock": req.use_mock},
        results={k: v for k, v in stats.items() if k != "errors"},
        user_id=user.id,
    )
    return {"stats": stats}


def _job_dict(j: Job) -> dict:
    return {
        "id": j.id,
        "company": j.company_name,
        "title": j.title,
        "title_normalized": j.title_normalized,
        "location": j.location,
        "location_normalized": j.location_normalized,
        "is_remote": j.is_remote,
        "salary_min": j.salary_min,
        "salary_max": j.salary_max,
        "salary_currency": j.salary_currency,
        "employment": j.employment,
        "skills": j.skills,
        "application_url": j.application_url,
        "posted_at": j.posted_at.isoformat() if j.posted_at else None,
        "applicants_count": j.applicants_count,
        "status": j.status,
        "ai_relevant": j.ai_relevant,
        "yoe_required": j.yoe_required,
        "description": (j.description[:400] + "…") if j.description and len(j.description) > 400 else j.description,
        "first_discovered_at": j.first_discovered_at.isoformat(),
        "last_seen_at": j.last_seen_at.isoformat(),
    }
