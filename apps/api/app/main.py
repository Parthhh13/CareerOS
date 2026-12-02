"""CareerOS FastAPI application factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text as sa_text

from app.api.routes.api import router
from app.api.routes.auth import router as auth_router
from app.api.routes.career import router as career_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.resume_import import router as resume_router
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
    app.include_router(career_router, prefix="/api")
    app.include_router(jobs_router, prefix="/api")
    app.include_router(resume_router, prefix="/api")
    return app


app = create_app()
