"""CareerOS FastAPI application factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text as sa_text

from app.api.routes.agent import router as agent_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.api import router
from app.api.routes.applications import router as applications_router
from app.api.routes.auth import router as auth_router
from app.api.routes.career import router as career_router
from app.api.routes.email import router as email_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.interview import router as interview_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.outreach import router as outreach_router
from app.api.routes.resume_import import router as resume_router
from app.api.routes.resumes import router as resumes_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.core.models import LLMClient, ModelRouter
from app.db.base import Base
from app.db.session import dispose_engine, get_engine
from app.security.permissions import Permission, registry

log = get_logger(__name__)


def _register_core_tools() -> None:
    """Register orchestrator tools (doc section 25). Expanded in later sprints."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.database.models.jobs import Job
    from app.db.session import get_session_factory

    user_id_holder: dict = {"id": None}

    @registry.register("search_jobs", "Search the stored job feed by keyword/location/freshness.", Permission.READ_ONLY)
    async def search_jobs(keyword: str | None = None, location: str | None = None,
                          posted_within_days: int | None = None, limit: int = 10) -> dict:
        factory = get_session_factory()
        async with factory() as db:
            query = select(Job)
            if keyword:
                kw = f"%{keyword.lower()}%"
                query = query.where(
                    Job.title_normalized.like(kw) | Job.title.like(kw) | Job.company_name.like(kw)
                )
            if location:
                query = query.where(Job.location_normalized == location.lower())
            if posted_within_days:
                cutoff = datetime.now(UTC) - timedelta(days=posted_within_days)
                query = query.where(Job.posted_at >= cutoff)
            rows = (await db.execute(query.order_by(Job.posted_at.desc().nullslast()).limit(limit))).scalars().all()
            return {
                "count": len(rows),
                "jobs": [
                    {"id": j.id, "company": j.company_name, "title": j.title,
                     "location": j.location, "status": j.status,
                     "application_url": j.application_url}
                    for j in rows
                ],
            }

    @registry.register("get_system_status", "Report system/model status.", Permission.READ_ONLY)
    async def get_system_status() -> dict:
        s = get_settings()
        return {"llm_configured": s.llm_configured, "endpoint": s.llm_base_url}

    @registry.register("get_analytics", "Return current job search analytics.", Permission.READ_ONLY)
    async def get_analytics() -> dict:
        return {"message": "Analytics available from Sprint 4 onward."}

    @registry.register("analyze_jd", "Analyze one job's description (role summary, must-haves, hidden priorities).", Permission.READ_ONLY)
    async def analyze_jd(job_id: int) -> dict:
        from sqlalchemy import select

        from app.database.models.intelligence import JDAnalysis

        factory = get_session_factory()
        async with factory() as db:
            row = (
                await db.execute(
                    select(JDAnalysis).where(JDAnalysis.job_id == job_id, JDAnalysis.user_id == user_id_holder["id"])
                )
            ).scalar_one_or_none()
            if row is None:
                return {"error": "No analysis yet — enrich the job first"}
            return {
                "role_summary": row.role_summary,
                "must_have": row.must_have,
                "preferred": row.preferred,
                "hidden_priorities": row.hidden_priorities,
                "seniority": row.seniority,
                "domain": row.domain,
                "suspicious": row.suspicious,
            }

    @registry.register("score_job", "Get the fit score and recommendation for one job.", Permission.READ_ONLY)
    async def score_job_tool(job_id: int) -> dict:
        from sqlalchemy import select

        from app.database.models.intelligence import JobScore

        factory = get_session_factory()
        async with factory() as db:
            row = (
                await db.execute(
                    select(JobScore).where(JobScore.job_id == job_id, JobScore.user_id == user_id_holder["id"])
                )
            ).scalar_one_or_none()
            if row is None:
                return {"error": "Not scored yet — enrich the job first"}
            return {
                "overall": row.overall,
                "recommendation": row.recommendation,
                "strengths": row.strengths,
                "gaps": row.gaps,
                "reason": row.reason,
            }

    @registry.register("explain_decision", "Explain why a job was scored/recommended the way it was.", Permission.READ_ONLY)
    async def explain_decision(job_id: int) -> dict:
        result = await score_job_tool(job_id)
        if "error" in result:
            return result
        return {"job_id": job_id, "explanation": result.get("reason"), **result}


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(get_settings().log_level)
    _register_core_tools()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.execute(sa_text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    client = LLMClient(ModelRouter().chat_config)
    ok = await client.health()
    log.info("startup", llm_endpoint=get_settings().llm_base_url, llm_reachable=ok)

    # resolve the primary user id for chat tools (single-user local system)
    try:
        from sqlalchemy import select as _sel

        from app.database.models.user import User as _User

        async with get_session_factory() as _db:
            _u = (await _db.execute(_sel(_User).where(_User.username == "parth"))).scalar_one_or_none()
            if _u:
                user_id_holder["id"] = _u.id
    except Exception as e:  # noqa: BLE001
        log.warning("user_id_resolution_failed", error=str(e))

    from app.workflows.job_search.scheduler import start_scheduler, stop_scheduler
    start_scheduler(get_settings().discovery_schedule)
    yield
    stop_scheduler()
    await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(title="CareerOS API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(agent_router, prefix="/api")
    app.include_router(applications_router, prefix="/api")
    app.include_router(outreach_router, prefix="/api")
    app.include_router(email_router, prefix="/api")
    app.include_router(interview_router, prefix="/api")
    app.include_router(analytics_router, prefix="/api")
    app.include_router(career_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    app.include_router(intelligence_router, prefix="/api")
    app.include_router(resume_router, prefix="/api")
    app.include_router(resumes_router, prefix="/api")
    return app


app = create_app()
