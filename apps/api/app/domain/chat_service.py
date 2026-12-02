"""Chat service v2 — intent-aware orchestration (doc sections 24, 43).

Natural language → intent → structured response cards (job lists, scores,
run progress) with LLM conversation as fallback. Never silently fails.
"""

from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import get_logger, get_trace_id
from app.core.models import LLMClient, ModelRouter
from app.database.models.intelligence import JobScore
from app.database.models.jobs import Job
from app.db.session import get_session_factory
from app.domain.intents import extract_intent, resolve_context

log = get_logger(__name__)

SYSTEM_PROMPT = (
    "You are Career Agent, the conversational control plane of CareerOS — a personal, "
    "local-first AI career operating system. You help the user find jobs, analyze them, "
    "tailor resumes, prepare applications, and track outreach. Be concise, factual, and "
    "grounded. Never fabricate details about the user's experience."
)

HELP_TEXT = (
    "I can:\n"
    "• Find jobs — \"find AI engineer jobs in Gurgaon\"\n"
    "• Filter — \"only show 80+ fit\"\n"
    "• Analyze — \"analyze the top 10 jobs\" (runs in background)\n"
    "• Explain — \"why is the AmEx one 66?\"\n"
    "• Discover — \"scan for new jobs\" (fetches from all sources)\n"
    "• Strong matches — \"what are my best matches?\"\n"
    "• Applications/interviews/analytics — coming as the tracker fills"
)


async def handle_chat(message: str, conversation_id: str, user_id: int | None = None) -> dict:
    """Process one chat turn. Returns reply + optional structured card. Never fails silently."""
    s = get_settings()
    trace_id = get_trace_id()

    await _persist(conversation_id, trace_id, "user", message, user_id=user_id)

    # 1. intent extraction (works even without LLM — deterministic)
    intent_data = extract_intent(message)
    intent = intent_data["intent"]
    entities = intent_data["entities"]

    # 2. context resolution ("that one" -> last discussed job) (doc section 43)
    context = resolve_context(message, _conversation_state(conversation_id))
    if context.get("job_id"):
        entities.setdefault("job_id", context["job_id"])

    if user_id:
        await _remember(conversation_id, intent, entities)

    # 3. route the intent
    try:
        result = await _route(intent, entities, user_id, message)
    except Exception as e:  # noqa: BLE001
        log.error("intent_route_failed", intent=intent, error=str(e))
        result = {"reply": f"⚠️ That failed: {e}", "card": None}

    reply, card = result.get("reply"), result.get("card")

    # 4. LLM enhancement for free-form intents (greeting/help handled above)
    if intent in ("UNKNOWN", "GREETING", "HELP") and s.llm_configured:
        llm_reply = await _llm_reply(message, conversation_id)
        if llm_reply:
            reply = llm_reply

    await _persist(conversation_id, trace_id, "assistant", reply, user_id=user_id, meta={"intent": intent})
    return {"reply": reply, "card": card, "intent": intent, "llm": "ok" if s.llm_configured else "unconfigured", "trace_id": trace_id}


async def _route(intent: str, entities: dict, user_id: int | None, message: str) -> dict:
    """Execute an intent against the database/tools (doc section 24 step 7)."""
    if user_id is None:
        return {"reply": "Sign in first so I can access your data.", "card": None}

    factory = get_session_factory()

    if intent == "GREETING":
        async with factory() as db:
            new_count = (
                await db.execute(
                    select(JobScore.overall).where(JobScore.user_id == user_id).order_by(JobScore.overall.desc()).limit(1)
                )
            ).scalar_one_or_none()
        top = f" Your strongest match is scoring {new_count}/100." if new_count else ""
        return {"reply": f"Hello! I'm your Career Agent.{top} What do you want to do?", "card": None}

    if intent == "HELP":
        return {"reply": HELP_TEXT, "card": None}

    if intent == "SEARCH_JOBS":
        return await _search_jobs_card(entities, user_id, factory)

    if intent == "FILTER_JOBS":
        threshold = entities.get("fit_threshold")
        if threshold:
            return await _search_jobs_card({"fit_threshold": threshold, "location": None, "posted_within_days": None}, user_id, factory)
        return {"reply": "What threshold? e.g. \"only show 80+ fit\"", "card": None}

    if intent == "STRONG_MATCHES":
        return await _strong_matches_card(user_id, factory)

    if intent == "ENRICH_FEED":
        return await _start_enrich_run(entities, user_id)

    if intent == "DISCOVER_JOBS":
        return await _start_discover_run(user_id)

    if intent == "EXPLAIN_DECISION":
        return await _explain_card(entities, user_id, factory, message)

    if intent == "SHOW_ANALYTICS":
        return await _analytics_card(user_id, factory)

    if intent == "SHOW_APPLICATIONS":
        return {"reply": "Application tracking lands in Sprint 6 — no applications recorded yet.", "card": None}

    if intent == "SHOW_INTERVIEWS":
        return {"reply": "Interview tracking lands in Sprint 6/10.", "card": None}

    if intent == "PREPARE_RESUME":
        return {"reply": "Resume tailoring lands in Sprint 6 — your Evidence Bank is ready for it.", "card": None}

    if intent == "UPDATE_JOB_POLICY":
        return {"reply": "Policy editing from chat lands with the Profile UI — for now edit it in Profile → Preferences.", "card": None}

    if intent == "UPDATE_PREFERENCES":
        return {"reply": "Preference updates from chat land in Sprint 6 — edit them in the Profile tab for now.", "card": None}

    # UNKNOWN → LLM handles below
    return {"reply": "", "card": None}


async def _search_jobs_card(entities: dict, user_id: int, factory) -> dict:
    from sqlalchemy import or_

    async with factory() as db:
        query = (
            select(Job, JobScore.overall, JobScore.recommendation)
            .outerjoin(JobScore, (JobScore.job_id == Job.id) & (JobScore.user_id == user_id))
            .where(Job.status.in_(["NEW", "ACTIVE"]), Job.ai_relevant == True)
        )
        if entities.get("keyword"):
            kw = f"%{entities['keyword'].lower()}%"
            query = query.where(or_(Job.title_normalized.like(kw), Job.title.like(kw), Job.company_name.like(kw)))
        if entities.get("location"):
            query = query.where(Job.location_normalized == entities["location"])
        threshold = entities.get("fit_threshold")
        if threshold:
            query = query.where(JobScore.overall >= threshold)

        rows = (
            await db.execute(
                query.order_by(JobScore.overall.desc().nullslast(), Job.posted_at.desc().nullslast()).limit(8)
            )
        ).all()

    if not rows:
        return {"reply": "No matching jobs found. Try \"scan for new jobs\" to fetch fresh postings.", "card": None}

    jobs_card = [
        {
            "job_id": r[0].id,
            "title": r[0].title[:60],
            "company": r[0].company_name,
            "location": r[0].location,
            "score": r[1],
            "application_url": r[0].application_url,
        }
        for r in rows
    ]
    header = f"Found {len(rows)} matching jobs" + (f" (fit ≥ {threshold})" if threshold else "") + ":"
    return {"reply": header, "card": {"type": "job_list", "jobs": jobs_card}}


async def _strong_matches_card(user_id: int, factory) -> dict:
    async with factory() as db:
        rows = (
            await db.execute(
                select(Job.company_name, Job.title, JobScore.overall, JobScore.recommendation, Job.id)
                .join(JobScore, JobScore.job_id == Job.id)
                .where(JobScore.user_id == user_id, JobScore.recommendation.in_(["STRONG", "GOOD"]))
                .order_by(JobScore.overall.desc())
                .limit(8)
            )
        ).all()
    if not rows:
        return {"reply": "No STRONG/GOOD matches yet — say \"analyze the top 20 jobs\" to score your feed.", "card": None}
    jobs_card = [
        {"job_id": r[4], "title": r[1][:60], "company": r[0], "location": None, "score": r[2], "application_url": None}
        for r in rows
    ]
    return {"reply": f"{len(rows)} strong/good matches:", "card": {"type": "job_list", "jobs": jobs_card}}


async def _start_enrich_run(entities: dict, user_id: int) -> dict:
    """Start background enrichment — returns run_id instantly (doc section 37)."""
    from app.database.models.audit import AgentRun
    from app.workflows.runs import start_background_run

    factory = get_session_factory()
    async with factory() as db:
        run = AgentRun(trace_id=get_trace_id(), agent="analyst", task="enrich_feed", status="running",
                       input_payload={"limit": entities.get("limit", 20)})
        db.add(run)
        await db.commit()
        await db.refresh(run)
    start_background_run(run.id, "enrich_feed", {"limit": entities.get("limit", 20)}, user_id)
    return {
        "reply": f"⚙️ Analyzing {entities.get('limit', 20)} jobs in the background (JD analysis + fit scoring). Run #{run.id} — I'll have results shortly; ask \"what are my strong matches?\" in a minute.",
        "card": {"type": "run_started", "run_id": run.id, "run_type": "enrich_feed"},
    }


async def _start_discover_run(user_id: int) -> dict:
    from app.database.models.audit import AgentRun
    from app.workflows.runs import start_background_run

    factory = get_session_factory()
    async with factory() as db:
        run = AgentRun(trace_id=get_trace_id(), agent="hunter", task="discover", status="running", input_payload={})
        db.add(run)
        await db.commit()
        await db.refresh(run)
    start_background_run(run.id, "discover", {}, user_id)
    return {
        "reply": f"⚙️ Scanning all watchlist companies for fresh postings (run #{run.id}). This takes a few minutes across ~40 sources.",
        "card": {"type": "run_started", "run_id": run.id, "run_type": "discover"},
    }


async def _explain_card(entities: dict, user_id: int, factory, message: str) -> dict:
    job_id = entities.get("job_id")
    async with factory() as db:
        if job_id is None:
            # "why did you reject X" / most recent scored job
            row = (
                await db.execute(
                    select(Job.company_name, Job.title, JobScore.overall, JobScore.recommendation, JobScore.reason, Job.id)
                    .join(JobScore, JobScore.job_id == Job.id)
                    .where(JobScore.user_id == user_id)
                    .order_by(JobScore.created_at.desc())
                    .limit(1)
                )
            ).first()
        else:
            row = (
                await db.execute(
                    select(Job.company_name, Job.title, JobScore.overall, JobScore.recommendation, JobScore.reason, Job.id)
                    .join(JobScore, JobScore.job_id == Job.id)
                    .where(JobScore.user_id == user_id, Job.id == job_id)
                )
            ).first()

    if row is None:
        return {"reply": "I don't have a scored job to explain yet — say \"analyze the top 20 jobs\" first.", "card": None}

    verdict = "recommend" if row[3] in ("STRONG", "GOOD") else "rated MAYBE/PASS"
    reply = f"{row[0]} — {row[1][:50]}: I {verdict} ({row[2]}/100). {row[4] or ''}"
    return {"reply": reply, "card": None}


async def _analytics_card(user_id: int, factory) -> dict:
    async with factory() as db:
        total_scored = (
            await db.execute(
                select(JobScore.overall).where(JobScore.user_id == user_id)
            )
        ).scalars().all()
    if not total_scored:
        return {"reply": "No analytics yet — score some jobs first.", "card": None}
    avg = sum(total_scored) / len(total_scored)
    strong = sum(1 for x in total_scored if x >= 85)
    good = sum(1 for x in total_scored if 70 <= x < 85)
    return {
        "reply": f"Feed analytics: {len(total_scored)} jobs scored, avg fit {avg:.0f}/100, {strong} STRONG, {good} GOOD. Interview-conversion analytics land in Sprint 11.",
        "card": None,
    }


async def _llm_reply(message: str, conversation_id: str) -> str | None:
    s = get_settings()
    client = LLMClient(ModelRouter().chat_config)
    try:
        history = await _history(conversation_id, limit=10)
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history, {"role": "user", "content": message}]
        return await client.chat(messages, temperature=0.4)
    except Exception as e:  # noqa: BLE001
        log.warning("llm_reply_failed", error=str(e))
        return None


def _conversation_state(conversation_id: str) -> dict:
    """In-memory conversation context (doc section 43). Simple per-conversation cache."""
    global _CONTEXT_CACHE
    try:
        _CONTEXT_CACHE
    except NameError:
        pass
    return _CONTEXT_CACHE.get(conversation_id, {})


_CONTEXT_CACHE: dict = {}


async def _remember(conversation_id: str, intent: str, entities: dict) -> None:
    """Track last-discussed job for context resolution (doc section 43)."""
    job_id = entities.get("job_id")
    if job_id:
        _CONTEXT_CACHE.setdefault(conversation_id, {})
        _CONTEXT_CACHE[conversation_id]["last_job_id"] = job_id


async def _history(conversation_id: str, limit: int = 10) -> list[dict]:
    from app.database.models.chat import ChatMessage

    factory = get_session_factory()
    async with factory() as db:
        subq = (
            select(ChatMessage.id)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
            .scalar_subquery()
        )
        rows = (await db.execute(select(ChatMessage).where(ChatMessage.id.in_(subq)).order_by(ChatMessage.id.asc()))).scalars().all()
        return [{"role": r.role, "content": r.content} for r in rows]


async def _persist(conversation_id: str, trace_id: str, role: str, content: str, meta: dict | None = None, user_id: int | None = None) -> None:
    from app.database.models.chat import ChatMessage

    factory = get_session_factory()
    async with factory() as session:
        session.add(ChatMessage(conversation_id=conversation_id, trace_id=trace_id, role=role, content=content, meta=meta or {}, user_id=user_id))
        await session.commit()
