"""API routes: health, chat, summary, tools."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.config import get_settings
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.user import User
from app.db.session import get_session
from app.domain.chat_service import handle_chat
from app.security.permissions import registry

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: str = "default"


class ChatResponse(BaseModel):
    reply: str
    card: dict | None = None
    intent: str | None = None
    llm: str
    trace_id: str


@router.get("/health")
async def health(db: AsyncSession = Depends(get_session)) -> dict:
    await db.execute(text("SELECT 1"))
    s = get_settings()
    return {
        "status": "ok",
        "env": s.app_env,
        "llm_configured": s.llm_configured,
        "llm_endpoint": s.llm_base_url,
    }


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, user: User = Depends(get_current_user)) -> ChatResponse:
    set_trace_id(new_trace_id())
    result = await handle_chat(req.message, req.conversation_id, user_id=user.id)
    await audit.action(
        action="CHAT_TURN",
        actor="user",
        reason=req.message[:200],
        parameters={"conversation_id": req.conversation_id},
        results={"llm": result["llm"]},
        user_id=user.id,
    )
    return ChatResponse(**result)


@router.get("/summary")
async def summary(db: AsyncSession = Depends(get_session)) -> dict:
    """Dashboard card counts — zeros for now, real data from Sprint 3+."""
    return {
        "jobs": {"new": 0, "strong": 0, "applications": 0},
        "applications": {"active": 0, "interviews": 0},
        "interviews": {"upcoming": 0},
        "resume": {"versions": 0},
    }


@router.get("/tools")
async def tools() -> dict:
    """Registered orchestrator tools with permission classes (doc sections 25, 38)."""
    return {"tools": registry.schema()}
