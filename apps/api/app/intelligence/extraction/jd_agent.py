"""JD Intelligence Agent (doc sections 12, 15).

LLM parses every relevant JD into structured analysis. Replaces the lexical
gate with real semantic understanding: is this an AI role? what are the
must-haves vs preferences? what are the hidden priorities?
"""
import json
import re

from app.core.logging import get_logger
from app.core.models import LLMClient, ModelRouter
from app.database.models.intelligence import JDAnalysis
from app.database.models.jobs import Job
from app.database.models.user import User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

PROMPT_VERSION = "v1"

JD_ANALYSIS_PROMPT = """You are a precise job-description analyst for an AI career system.
Analyze the job description below and return ONLY valid JSON with this exact shape:
{
  "is_ai_role": true/false,
  "ai_confidence": 0-100,
  "role_summary": "1-2 sentences: what they actually need",
  "must_have": [{"requirement": "...", "category": "skill|experience|education|other"}],
  "preferred": [{"requirement": "...", "category": "skill|experience|education|other"}],
  "hidden_priorities": ["what they actually care about most, ranked"],
  "tech_stack": ["concrete technologies named or implied"],
  "seniority": "junior|mid|senior|staff|lead",
  "domain": "e.g. fintech, healthcare, defence, ecommerce, SaaS",
  "yoe_min": number or null,
  "yoe_max": number or null,
  "interview_topics": ["likely interview questions/topics"],
  "suspicious": ["red flags: unrealistic requirements, vague scope, low pay signals"]
}

Rules:
- is_ai_role: TRUE only if the core work is building/applying AI/ML/LLM systems.
  A role that merely mentions "AI" in passing (sales, sourcing, generic PM) is FALSE.
- must_have vs preferred: be strict. Only hard requirements are must_have.
  "nice to have", "preferred", "plus" items go to preferred.
- yoe_min: minimum years of experience REQUIRED (parse "5+ years" -> 5).
  If unstated, null.
- Never invent requirements not present or clearly implied in the JD.

COMPANY: {company}
TITLE: {title}

JOB DESCRIPTION:
{description}
"""


def _extract_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise ValueError("LLM did not return valid JSON") from None


async def analyze_job(job: Job, user: User, db: AsyncSession, force: bool = False) -> JDAnalysis | None:
    """Analyze one job's JD via LLM. Idempotent unless force=True."""
    if not force:
        existing = (
            await db.execute(
                select(JDAnalysis).where(
                    JDAnalysis.job_id == job.id,
                    JDAnalysis.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if existing:
            return existing

    description = job.description or ""
    if len(description.strip()) < 30:
        log.info("jd_analysis_skipped_no_description", job_id=job.id)
        return None

    client = LLMClient(ModelRouter().chat_config)
    prompt = (
        JD_ANALYSIS_PROMPT
        .replace("{company}", job.company_name)
        .replace("{title}", job.title)
        .replace("{description}", description[:8000])
    )
    raw = await client.chat([{"role": "user", "content": prompt}], temperature=0.1)
    data = _extract_json(raw)

    analysis = JDAnalysis(
        job_id=job.id,
        user_id=user.id,
        is_ai_role=bool(data.get("is_ai_role", False)),
        ai_confidence=int(data.get("ai_confidence", 0) or 0),
        role_summary=data.get("role_summary"),
        must_have=data.get("must_have") or [],
        preferred=data.get("preferred") or [],
        hidden_priorities=data.get("hidden_priorities") or [],
        tech_stack=data.get("tech_stack") or [],
        seniority=data.get("seniority"),
        domain=data.get("domain"),
        yoe_min=data.get("yoe_min"),
        yoe_max=data.get("yoe_max"),
        interview_topics=data.get("interview_topics") or [],
        suspicious=data.get("suspicious") or [],
        prompt_version=PROMPT_VERSION,
    )
    db.add(analysis)
    await db.commit()
    await db.refresh(analysis)
    log.info("jd_analyzed", job_id=job.id, is_ai=analysis.is_ai_role, yoe_min=analysis.yoe_min)
    return analysis
