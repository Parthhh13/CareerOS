"""Intelligence API (doc sections 13, 14, 15): analyze, score, explain, policy."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.intelligence import JDAnalysis, JobPolicy, JobScore
from app.database.models.jobs import Job
from app.database.models.user import User
from app.db.session import get_session
from app.intelligence.scoring.engine import score_job
from app.workflows.job_search.intelligence import enrich_feed, enrich_job, seed_default_policy

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


@router.post("/jobs/{job_id}/enrich")
async def enrich_one(
    job_id: int,
    force: bool = False,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Analyze + score one job on demand."""
    set_trace_id(new_trace_id())
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    result = await enrich_job(job, user, db, force=force)
    return result


@router.post("/feed/enrich")
async def enrich_all(
    limit: int = 40,
    statuses: list[str] | None = None,
    user: User = Depends(get_current_user),
) -> dict:
    """Enrich jobs missing intelligence (JD analysis + scoring)."""
    set_trace_id(new_trace_id())
    stats = await enrich_feed(user, statuses=statuses, limit=limit)
    return {"stats": {k: v for k, v in stats.items() if k != "results"}}


@router.get("/jobs/{job_id}/analysis")
async def get_analysis(
    job_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    row = (
        await db.execute(
            select(JDAnalysis).where(JDAnalysis.job_id == job_id, JDAnalysis.user_id == user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        return {"analysis": None}
    return {"analysis": _analysis_dict(row)}


@router.get("/jobs/{job_id}/score")
async def get_score(
    job_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    row = (
        await db.execute(
            select(JobScore).where(JobScore.job_id == job_id, JobScore.user_id == user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        return {"score": None}
    return {"score": _score_dict(row)}


class ScoreRequest(BaseModel):
    force: bool = False


@router.post("/jobs/{job_id}/score")
async def score_one(
    job_id: int,
    req: ScoreRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Score one job (fresh or cached)."""
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    score = await score_job(job, user, db, force=bool(req.force if req else False))
    await audit.action("JOB_SCORED", actor="user", user_id=user.id, parameters={"job_id": job_id}, results={"overall": score.overall if score else None})
    return {"score": _score_dict(score) if score else None}


@router.get("/jobs/{job_id}/explain")
async def explain(
    job_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """Explainable decision (doc section 14): score + analysis + reason."""
    score = (
        await db.execute(
            select(JobScore).where(JobScore.job_id == job_id, JobScore.user_id == user.id)
        )
    ).scalar_one_or_none()
    analysis = (
        await db.execute(
            select(JDAnalysis).where(JDAnalysis.job_id == job_id, JDAnalysis.user_id == user.id)
        )
    ).scalar_one_or_none()
    if score is None and analysis is None:
        raise HTTPException(404, "No intelligence for this job yet — enrich it first")
    return {
        "explanation": {
            "score": _score_dict(score) if score else None,
            "role_summary": analysis.role_summary if analysis else None,
            "hidden_priorities": analysis.hidden_priorities if analysis else [],
            "suspicious": analysis.suspicious if analysis else [],
            "reason": score.reason if score else None,
        }
    }


# ---------- job policy (doc section 15) ----------
class PolicyIn(BaseModel):
    key: str
    value: dict


@router.get("/policy")
async def get_policy(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    rows = (await db.execute(select(JobPolicy).where(JobPolicy.user_id == user.id))).scalars().all()
    return {"policy": {r.key: r.value for r in rows}}


@router.put("/policy/{key}")
async def put_policy(
    key: str, req: PolicyIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    row = (
        await db.execute(
            select(JobPolicy).where(JobPolicy.user_id == user.id, JobPolicy.key == key)
        )
    ).scalar_one_or_none()
    if row is None:
        row = JobPolicy(user_id=user.id, key=key, value=req.value)
        db.add(row)
    else:
        row.value = req.value
    await db.commit()
    await db.refresh(row)
    await audit.action("JOB_POLICY_UPDATE", actor="user", user_id=user.id, parameters={"key": key}, results=row.value)
    return {"policy": {key: row.value}}


@router.post("/policy/seed")
async def seed_policy(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    """Seed default policy from user answers (idempotent)."""
    await seed_default_policy(user, db, force=False)
    return await get_policy(user=user, db=db)


def _score_dict(s: JobScore) -> dict:
    return {
        "overall": s.overall,
        "recommendation": s.recommendation,
        "dimensions": {
            "technical": s.dim_technical,
            "experience": s.dim_experience,
            "location": s.dim_location,
            "salary": s.dim_salary,
            "domain": s.dim_domain,
        },
        "llm_technical": s.llm_technical,
        "evidence_used": s.evidence_used,
        "strengths": s.strengths,
        "gaps": s.gaps,
        "reason": s.reason,
        "prompt_version": s.prompt_version,
    }


def _analysis_dict(a: JDAnalysis) -> dict:
    return {
        "is_ai_role": a.is_ai_role,
        "ai_confidence": a.ai_confidence,
        "role_summary": a.role_summary,
        "must_have": a.must_have,
        "preferred": a.preferred,
        "hidden_priorities": a.hidden_priorities,
        "tech_stack": a.tech_stack,
        "seniority": a.seniority,
        "domain": a.domain,
        "yoe_min": a.yoe_min,
        "yoe_max": a.yoe_max,
        "interview_topics": a.interview_topics,
        "suspicious": a.suspicious,
        "prompt_version": a.prompt_version,
    }
