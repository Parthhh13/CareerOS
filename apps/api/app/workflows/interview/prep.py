"""Interview preparation service (doc section 33).

JD-derived + company-specific questions, project mapping from the Evidence
Bank, story bank, weak areas. Grounded — never invents.
"""
import json
import re

from app.core.logging import get_logger
from app.core.models import LLMClient, ModelRouter
from app.database.models.applications import Application
from app.database.models.intelligence import JDAnalysis
from app.database.models.interview import InterviewPrep, InterviewQuestion
from app.database.models.jobs import Job
from app.database.models.user import User
from app.intelligence.embeddings.service import search_evidence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

PROMPT_VERSION = "v1"

INTERVIEW_PROMPT = """You are an interview preparation coach with access to the candidate's VERIFIED
evidence only. Generate a preparation pack for one interview.

RULES:
- Use ONLY the JD and evidence below. Never invent project details.
- Map every project question to actual evidence.
- Weak areas: infer ONLY from gaps between must-haves and evidence.

INTERVIEW TYPE: {interview_type}
JOB: {title} at {company}
MUST-HAVE REQUIREMENTS: {must_have}
PREFERRED REQUIREMENTS: {preferred}

CANDIDATE'S VERIFIED EVIDENCE:
{evidence}

Return ONLY valid JSON:
{{
  "jd_questions": [{"question": "...", "topic": "...", "answer_hint": "which evidence to cite"}],
  "technical_topics": ["..."],
  "behavioral_questions": [{"question": "...", "hint": "..."}],
  "company_questions": [{"question": "...", "why": "..."}],
  "salary_guidance": "brief guidance",
  "questions_to_ask": ["..."],
  "weak_areas": ["gap between requirement and evidence"]
}}
"""

STORY_PROMPT = """You are an interview coach. Based on the candidate's VERIFIED evidence, draft a
STAR-format story bank entry (Situation, Task, Action, Result — 4 short bullet lines each).

TOPIC: {topic}
VERIFIED EVIDENCE:
{evidence}

Return ONLY valid JSON: {{"situation": "...", "task": "...", "action": "...", "result": "..."}}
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


async def prepare_interview(
    application_id: int,
    user: User,
    db: AsyncSession,
    interview_type: str = "technical",
    force: bool = False,
) -> dict:
    """Generate a full interview preparation pack for one application."""
    app = await db.get(Application, application_id)
    if app is None or app.user_id != user.id:
        return {"error": "Application not found"}

    if not force:
        existing = (
            await db.execute(
                select(InterviewPrep).where(
                    InterviewPrep.user_id == user.id,
                    InterviewPrep.application_id == application_id,
                    InterviewPrep.interview_type == interview_type,
                )
            )
        ).scalars().first()
        if existing:
            questions = (
                await db.execute(select(InterviewQuestion).where(InterviewQuestion.prep_id == existing.id))
            ).scalars().all()
            return {"prep": _prep_dict(existing), "questions": [_q_dict(q) for q in questions]}

    job = await db.get(Job, app.job_id)
    analysis = (
        await db.execute(
            select(JDAnalysis).where(JDAnalysis.job_id == app.job_id, JDAnalysis.user_id == user.id)
        )
    ).scalar_one_or_none()

    jd_text = f"{app.job_title}. {job.description or ''}" if job else app.job_title
    evidence_items = await search_evidence(user.id, jd_text[:400], db, limit=8)

    evidence_block = "\n".join(
        f"- [{e.get('skill')}] {e.get('evidence', '')[:120]}" for e in evidence_items
    ) or "- (none)"

    client = LLMClient(ModelRouter().chat_config)
    prompt = (
        INTERVIEW_PROMPT
        .replace("{interview_type}", interview_type)
        .replace("{title}", app.job_title)
        .replace("{company}", app.company_name)
        .replace("{must_have}", json.dumps(analysis.must_have if analysis else [])[:1000])
        .replace("{preferred}", json.dumps(analysis.preferred if analysis else [])[:500])
        .replace("{evidence}", evidence_block[:2500])
    )
    raw = await client.chat([{"role": "user", "content": prompt}], temperature=0.2)
    data = _extract_json(raw)

    prep = InterviewPrep(
        user_id=user.id,
        application_id=application_id,
        interview_type=interview_type,
        jd_questions=data.get("jd_questions") or [],
        technical_topics=data.get("technical_topics") or [],
        behavioral_questions=data.get("behavioral_questions") or [],
        company_questions=data.get("company_questions") or [],
        salary_guidance=data.get("salary_guidance"),
        questions_to_ask=data.get("questions_to_ask") or [],
        weak_areas=data.get("weak_areas") or [],
        prompt_version=PROMPT_VERSION,
    )
    db.add(prep)
    await db.flush()

    # persist individual questions for mock-interview mode
    rows = []
    for q in (data.get("jd_questions") or [])[:8]:
        rows.append((prep.id, "jd", q.get("question", ""), q.get("topic"), q.get("answer_hint")))
    for q in (data.get("behavioral_questions") or [])[:5]:
        rows.append((prep.id, "behavioral", q.get("question", ""), None, q.get("hint")))
    for r in rows:
        db.add(InterviewQuestion(prep_id=r[0], question_type=r[1], question=r[2], topic=r[3], answer_hint=r[4]))
    await db.commit()
    await db.refresh(prep)

    log.info("interview_prep_generated", prep_id=prep.id, application_id=application_id)
    return {"prep": _prep_dict(prep), "message": f"Preparation pack ready ({interview_type})."}


async def generate_story(topic: str, user: User, db: AsyncSession) -> dict:
    """STAR-format story from verified evidence (doc section 33 story bank)."""
    evidence_items = await search_evidence(user.id, topic[:300], db, limit=5)
    evidence_block = "\n".join(f"- [{e.get('skill')}] {e.get('evidence', '')[:130]}" for e in evidence_items) or "- (none)"

    client = LLMClient(ModelRouter().chat_config)
    prompt = (
        STORY_PROMPT.replace("{topic}", topic).replace("{evidence}", evidence_block[:2200])
    )
    raw = await client.chat([{"role": "user", "content": prompt}], temperature=0.3)
    story = _extract_json(raw)
    story["topic"] = topic
    return {"story": story}


def _prep_dict(p: InterviewPrep) -> dict:
    return {
        "id": p.id,
        "application_id": p.application_id,
        "interview_type": p.interview_type,
        "jd_questions": p.jd_questions,
        "technical_topics": p.technical_topics,
        "behavioral_questions": p.behavioral_questions,
        "company_questions": p.company_questions,
        "salary_guidance": p.salary_guidance,
        "questions_to_ask": p.questions_to_ask,
        "weak_areas": p.weak_areas,
        "prompt_version": p.prompt_version,
    }


def _q_dict(q: InterviewQuestion) -> dict:
    return {"question": q.question, "type": q.question_type, "topic": q.topic, "answer_hint": q.answer_hint}
