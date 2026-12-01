"""Chat service — LLM round-trip with graceful degradation (doc section 45)."""
from app.core.config import get_settings
from app.core.logging import get_logger, get_trace_id
from app.core.models import LLMClient, ModelRouter
from app.db.base import ChatMessage
from app.db.session import get_session_factory

log = get_logger(__name__)

SYSTEM_PROMPT = (
    "You are Career Agent, the conversational control plane of CareerOS — a personal, "
    "local-first AI career operating system. You help the user find jobs, analyze them, "
    "tailor resumes, prepare applications, and track outreach. Be concise, factual, and "
    "grounded. Never fabricate details about the user's experience."
)


async def handle_chat(message: str, conversation_id: str, user_id: int | None = None) -> dict:
    """Process one chat turn. Never silently fails — returns a structured error card."""
    s = get_settings()
    router = ModelRouter()
    client = LLMClient(router.chat_config)
    trace_id = get_trace_id()

    await _persist(conversation_id, trace_id, "user", message, user_id=user_id)

    if not s.llm_configured:
        reply = (
            "LLM endpoint is not configured yet. Fill in `.env` (LLM_BASE_URL, LLM_API_KEY, "
            "LLM_MODEL) and restart — then I can run at full capacity."
        )
        await _persist(conversation_id, trace_id, "assistant", reply, user_id=user_id, meta={"llm": "unconfigured"})
        return {"reply": reply, "llm": "unconfigured", "trace_id": trace_id}

    history = await _history(conversation_id, limit=12)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history, {"role": "user", "content": message}]

    try:
        reply = await client.chat(messages)
    except Exception as e:  # noqa: BLE001 — any LLM failure becomes a structured error card (doc section 45)
        log.error("chat_llm_failed", error=str(e))
        reply = f"⚠️ I could not reach the model endpoint, so I could not process that. ({e})"
        await _persist(conversation_id, trace_id, "assistant", reply, user_id=user_id, meta={"error": True})
        return {"reply": reply, "llm": "error", "trace_id": trace_id}

    await _persist(conversation_id, trace_id, "assistant", reply, user_id=user_id)
    return {"reply": reply, "llm": "ok", "trace_id": trace_id}


async def _history(conversation_id: str, limit: int = 12) -> list[dict]:
    factory = get_session_factory()
    async with factory() as session:
        rows = (
            (await session.execute(_select_history(conversation_id, limit))).scalars().all()
        )
        return [{"role": r.role, "content": r.content} for r in rows]


def _select_history(conversation_id: str, limit: int):
    from sqlalchemy import select

    subq = (
        select(ChatMessage.id)
        .where(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
        .scalar_subquery()
    )
    return select(ChatMessage).where(ChatMessage.id.in_(subq)).order_by(ChatMessage.id.asc())


async def _persist(conversation_id: str, trace_id: str, role: str, content: str, meta: dict | None = None, user_id: int | None = None) -> None:
    factory = get_session_factory()
    async with factory() as session:
        session.add(ChatMessage(conversation_id=conversation_id, trace_id=trace_id, role=role, content=content, meta=meta or {}, user_id=user_id))
        await session.commit()
