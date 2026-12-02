"""Intelligence enrichment pipeline (doc sections 12-15): analyze -> score -> audit.

Idempotent. Runs on-demand, after discovery (auto for NEW), or as backfill.
"""
from app.core.audit import audit
from app.core.logging import get_logger
from app.database.models.intelligence import JobPolicy, JobScore
from app.database.models.jobs import Job
from app.database.models.user import User
from app.db.session import get_session_factory
from app.intelligence.extraction.jd_agent import analyze_job
from app.intelligence.scoring.engine import score_job
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)


async def enrich_job(job: Job, user: User, db: AsyncSession, force: bool = False) -> dict:
    """Full intelligence pass for one job: JD analysis + fit score."""
    result = {"job_id": job.id, "analyzed": False, "scored": False, "overall": None, "recommendation": None}
    try:
        analysis = await analyze_job(job, user, db, force=force)
        result["analyzed"] = analysis is not None
        score = await score_job(job, user, db, force=force)
        if score:
            result["scored"] = True
            result["overall"] = score.overall
            result["recommendation"] = score.recommendation
        await audit.action(
            action="JOB_ENRICHED",
            actor="agent",
            reason="Intelligence pipeline",
            parameters={"job_id": job.id},
            results={"overall": score.overall if score else None},
            user_id=user.id,
        )
    except Exception as e:  # noqa: BLE001 — never silently fail (doc section 45)
        log.warning("enrich_job_failed", job_id=job.id, error=str(e))
        result["error"] = str(e)[:200]
    return result


async def enrich_feed(user: User, statuses: list[str] | None = None, limit: int = 60, force: bool = False) -> dict:
    """Enrich the user's feed: JD analysis + scoring for jobs missing intelligence."""
    factory = get_session_factory()
    stats = {"processed": 0, "analyzed": 0, "scored": 0, "errors": 0, "results": []}
    statuses = statuses or ["NEW", "ACTIVE"]

    async with factory() as db:
        query = (
            select(Job)
            .outerjoin(JobScore, (JobScore.job_id == Job.id) & (JobScore.user_id == user.id))
            .where(Job.status.in_(statuses))
            .where(JobScore.id.is_(None) if not force else Job.id.isnot(None))
            .order_by(Job.posted_at.desc().nullslast())
            .limit(limit)
        )
        jobs = (await db.execute(query)).scalars().unique().all()
        for job in jobs:
            r = await enrich_job(job, user, db, force=force)
            stats["processed"] += 1
            stats["analyzed"] += 1 if r.get("analyzed") else 0
            stats["scored"] += 1 if r.get("scored") else 0
            stats["errors"] += 1 if r.get("error") else 0
            stats["results"].append(r)

    log.info("feed_enriched", user_id=user.id, **{k: v for k, v in stats.items() if k != "results"})
    return stats


async def seed_default_policy(user: User, db: AsyncSession, force: bool = False) -> None:
    """Seed job policy from the user's answers (doc section 15) — idempotent."""
    existing = (
        await db.execute(select(JobPolicy).where(JobPolicy.user_id == user.id))
    ).scalars().all()
    if existing and not force:
        return
    if existing:
        for row in existing:
            await db.delete(row)
        await db.flush()

    defaults = [
        ("target_roles", {
            "roles": ["AI Engineer", "GenAI Engineer", "Agentic AI Engineer", "LLM Engineer",
                      "Applied AI Engineer", "AI/ML Engineer", "ML Engineer", "AI Product Engineer",
                      "Data Scientist", "NLP Engineer", "Computer Vision Engineer", "AI Automation Engineer"],
            "keywords": ["AI", "ML", "LLM", "GenAI", "Agentic AI", "Automation", "Data Science", "NLP", "CV"],
            "note": "Any AI domain role (user answer)",
        }),
        ("locations", {
            "preferred": ["delhi", "gurgaon", "gurugram"],
            "secondary": ["noida"],
            "acceptable": ["bangalore", "hyderabad", "pune"],
            "remote_open": True,
            "note": "Delhi/Ggn first, then Noida, then BLR/Hyd/Pune; global remote open (user answer)",
        }),
        ("salary", {"min": 13, "preferred": 15, "stretch": 20, "currency": "LPA"}),
        ("yoe", {"max_applicable": 3, "note": "User applies to 0-3 YOE requirements; 5+ hidden"}),
        ("avoid", {
            "roles": ["SOC Analyst (pure)", "Pure frontend", "Data entry", "Generic support"],
            "note": "From user preferences",
        }),
        ("thresholds", {"STRONG": 85, "GOOD": 70, "MAYBE": 55}),
    ]
    for key, value in defaults:
        db.add(JobPolicy(user_id=user.id, key=key, value=value, source="user"))
    await db.commit()
    log.info("job_policy_seeded", user_id=user.id)
