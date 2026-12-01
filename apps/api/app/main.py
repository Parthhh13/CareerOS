"""CareerOS FastAPI application factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text as sa_text

from app.api.routes.api import router
from app.api.routes.auth import router as auth_router
from app.api.routes.career import router as career_router
from app.api.routes.resume_import import router as resume_router
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.core.models import LLMClient, ModelRouter
from app.db.base import Base
from app.db.session import dispose_engine, get_engine
from app.security.permissions import Permission, registry

log = get_logger(__name__)


def _register_core_tools() -> None:
    """Register Sprint 1 core tools (doc section 25). Expanded in later sprints."""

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
    yield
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
    app.include_router(resume_router, prefix="/api")
    return app


app = create_app()
