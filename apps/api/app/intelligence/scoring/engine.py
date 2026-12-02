"""Fit scoring engine (doc sections 13, 14) — hybrid deterministic + LLM.

Deterministic dimensions: location, salary, experience (vs job policy).
LLM-judged: technical match grounded in retrieved Evidence Bank items.
Hard vs soft split: preferred-skill gaps never tank the score (doc section 13).
"""

import json

from app.core.logging import get_logger
from app.core.models import LLMClient, ModelRouter
from app.database.models.intelligence import JDAnalysis, JobPolicy, JobScore
from app.database.models.jobs import Job
from app.database.models.user import User
from app.intelligence.embeddings.service import search_evidence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

PROMPT_VERSION = "v1"

# Recommendation thresholds (doc section 13, configurable)
THRESHOLDS = {"STRONG": 85, "GOOD": 70, "MAYBE": 55}  # below MAYBE -> PASS


def _location_score(job_loc: str | None, policy_locations: dict) -> int:
    """Score vs user's location priority (Delhi/Gurgaon first)."""
    if not job_loc:
        return 60  # unknown — neutral
    low = job_loc.lower()
    if "remote" in low:
        return 90 if policy_locations.get("remote_open", True) else 50
    preferred = [c.lower() for c in policy_locations.get("preferred", [])]
    secondary = [c.lower() for c in policy_locations.get("secondary", [])]
    acceptable = [c.lower() for c in policy_locations.get("acceptable", [])]
    if any(c in low for c in preferred):
        return 100
    if any(c in low for c in secondary):
        return 85
    if any(c in low for c in acceptable):
        return 70
    # other India metro
    india_metros = ["mumbai", "chennai", "kolkata", "india"]
    if any(c in low for c in india_metros):
        return 55
    return 30  # non-India


def _salary_score(job_min: float | None, job_max: float | None, bands: dict) -> int:
    """Score vs user's salary bands (13/15/20 LPA)."""
    if job_min is None:
        return 60  # unknown — neutral
    minimum = bands.get("min", 13)
    preferred = bands.get("preferred", 15)
    stretch = bands.get("stretch", 20)
    # use the top of the range if present
    top = job_max or job_min
    if top < minimum:
        return 35
    if top < preferred:
        return 75
    if top <= stretch:
        return 100
    return 100  # above stretch — even better


def _experience_score(yoe_required: float | None, ceiling: float) -> int:
    """User applies to 0-3 YOE; 5+ minimums are bad."""
    if yoe_required is None:
        return 75  # unknown
    if yoe_required <= ceiling:
        return 100
    if yoe_required <= ceiling + 1:
        return 60
    return 25


def _keyword_overlap_score(jd_text: str, user_skills: list[str]) -> int:
    if not jd_text or not user_skills:
        return 50
    low = jd_text.lower()
    hits = sum(1 for s in user_skills if s.lower() in low)
    coverage = hits / max(len(user_skills), 1)
    return int(min(100, 40 + coverage * 120))


TECH_MATCH_PROMPT = """You are a strict technical-fit judge for an AI career system.
Given a job's requirements and the candidate's VERIFIED evidence below, judge technical fit.

RULES:
- Use ONLY the evidence provided. If the evidence does not mention a technology,
  the candidate does NOT have it — never assume.
- Missing PREFERRED skills must not lower the score. Only must-have gaps count against.
- Score 0-100: 90+ = strong match on core stack; 70+ = good; 50+ = partial; <50 = weak.

JOB: {title} at {company}
MUST-HAVE: {must_have}
PREFERRED: {preferred}

CANDIDATE'S VERIFIED EVIDENCE (the ONLY source of truth about the candidate):
{evidence}

Return ONLY valid JSON:
{{"score": 0-100, "strengths": [{{"text": "matched strength", "evidence_topic": "skill name"}}], "gaps": [{{"text": "missing must-have", "hard": true}}]}}
"""


async def score_job(job: Job, user: User, db: AsyncSession, force: bool = False) -> JobScore | None:
    """Hybrid fit score for one job. Idempotent unless force=True."""
    if not force:
        existing = (
            await db.execute(
                select(JobScore).where(JobScore.job_id == job.id, JobScore.user_id == user.id)
            )
        ).scalar_one_or_none()
        if existing:
            return existing

    # --- policy (doc section 15) ---
    policies = dict(
        (await db.execute(select(JobPolicy).where(JobPolicy.user_id == user.id))).all()
        if False
        else [
            (p.key, p.value)
            for p in (
                await db.execute(select(JobPolicy).where(JobPolicy.user_id == user.id))
            ).scalars().all()
        ]
    )
    bands = policies.get("salary", {"min": 13, "preferred": 15, "stretch": 20})
    locations = policies.get("locations", {"preferred": ["delhi", "gurgaon"], "remote_open": True})
    yoe_ceiling = float(policies.get("yoe", {"max_applicable": 3}).get("max_applicable", 3))

    # --- candidate skills ---
    from app.database.models.career import Skill

    skills = (await db.execute(select(Skill).where(Skill.user_id == user.id))).scalars().all()
    user_skills = [s.name for s in skills]

    # --- deterministic dimensions ---
    dim_location = _location_score(job.location_normalized or job.location, locations)
    dim_salary = _salary_score(job.salary_min, job.salary_max, bands)
    dim_experience = _experience_score(job.yoe_required, yoe_ceiling)
    dim_technical = _keyword_overlap_score(f"{job.title} {job.description or ''}", user_skills)
    dim_domain = 70  # refined by LLM signal below

    # --- JD analysis (must-have/preferred) ---
    analysis = (
        await db.execute(
            select(JDAnalysis).where(JDAnalysis.job_id == job.id, JDAnalysis.user_id == user.id)
        )
    ).scalar_one_or_none()

    must_have = analysis.must_have if analysis else []
    preferred = analysis.preferred if analysis else []

    # --- evidence retrieval (grounded, doc section 7) ---
    evidence_items: list[dict] = []
    jd_text = f"{job.title}. {job.description or ''}"
    try:
        evidence_items = await search_evidence(user.id, jd_text[:500], db, limit=6)
    except Exception as e:  # noqa: BLE001
        log.warning("evidence_retrieval_failed", job_id=job.id, error=str(e))

    evidence_block = "\n".join(
        f"- [{e.get('skill')}] {e.get('evidence', '')[:200]} (context: {e.get('context', '')})"
        for e in evidence_items
    ) or "- (no evidence retrieved)"

    # --- LLM technical judgment (evidence-grounded) ---
    llm_technical: int | None = None
    strengths: list[dict] = []
    gaps: list[dict] = []
    client = LLMClient(ModelRouter().chat_config)
    try:
        raw = await client.chat(
            [
                {
                    "role": "user",
                    "content": TECH_MATCH_PROMPT.format(
                        title=job.title,
                        company=job.company_name,
                        must_have=json.dumps(must_have)[:1500],
                        preferred=json.dumps(preferred)[:800],
                        evidence=evidence_block[:3000],
                    ),
                }
            ],
            temperature=0.1,
        )
        import json as _json
        import re as _re

        cleaned = _re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=_re.MULTILINE)
        try:
            data = _json.loads(cleaned)
        except _json.JSONDecodeError:
            match = _re.search(r"\{.*\}", cleaned, flags=_re.DOTALL)
            data = _json.loads(match.group(0)) if match else {}
        llm_technical = int(data.get("score", 0) or 0)
        strengths = data.get("strengths") or []
        gaps = data.get("gaps") or []
    except Exception as e:  # noqa: BLE001 — LLM failure falls back to deterministic only
        log.warning("llm_tech_match_failed", job_id=job.id, error=str(e))
        import traceback

        log.debug("llm_tech_match_trace", trace=traceback.format_exc()[-500:])

    # blend: LLM judgment weighted 60%, keyword overlap 40% (when LLM available)
    if llm_technical is not None:
        final_technical = int(0.6 * llm_technical + 0.4 * dim_technical)
    else:
        final_technical = dim_technical

    overall = int(
        0.40 * final_technical + 0.20 * dim_experience + 0.20 * dim_location + 0.10 * dim_salary + 0.10 * dim_domain
    )

    recommendation = "PASS"
    for rec in ("STRONG", "GOOD", "MAYBE"):
        if overall >= THRESHOLDS[rec]:
            recommendation = rec
            break

    # --- explanation (doc section 14): always present ---
    parts = [f"Technical match {final_technical}/100"]
    if llm_technical is not None:
        parts.append(f"LLM-judged {llm_technical} against verified evidence")
    if job.yoe_required:
        parts.append(f"requires {job.yoe_required:g}+ years (your ceiling {yoe_ceiling:g})")
    parts.append(f"location {dim_location}/100, salary {dim_salary}/100")
    hard_gaps = [g.get("text") for g in gaps if g.get("hard")]
    if hard_gaps:
        parts.append(f"must-have gaps: {', '.join(str(g) for g in hard_gaps[:3])}")
    reason = ". ".join(str(p) for p in parts) + f". Overall {overall}/100 -> {recommendation}."

    score = JobScore(
        job_id=job.id,
        user_id=user.id,
        overall=overall,
        recommendation=recommendation,
        dim_technical=final_technical,
        dim_experience=dim_experience,
        dim_location=dim_location,
        dim_salary=dim_salary,
        dim_domain=dim_domain,
        llm_technical=llm_technical,
        evidence_used=[e.get("id") for e in evidence_items if e.get("id")],
        strengths=strengths,
        gaps=gaps,
        reason=reason,
        prompt_version=PROMPT_VERSION,
    )
    db.add(score)
    await db.commit()
    await db.refresh(score)
    log.info("job_scored", job_id=job.id, overall=overall, recommendation=recommendation)
    return score
