"""Resume generation pipeline (doc sections 7, 16, 17).

JD → evidence retrieval → plan → generate → validate → immutable version.
Every bullet must trace to Evidence Bank items — never invented.
"""
import json
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.models import LLMClient, ModelRouter
from app.database.models.career import Evidence
from app.database.models.intelligence import JobScore
from app.database.models.jobs import Job
from app.database.models.resume_models import ResumeVersion
from app.database.models.user import User
from app.intelligence.embeddings.service import search_evidence

log = get_logger(__name__)

PROMPT_VERSION = "v1"

RESUME_PROMPT = """You are a truthful resume tailoring engine. Given the candidate's MASTER resume
content and VERIFIED evidence, produce a tailored resume for one job.

ABSOLUTE RULES:
- Use ONLY facts present in the master content and evidence. NEVER invent:
  employers, dates, technologies, metrics, or experience.
- Preserve all dates and employers exactly as written.
- Prioritize experience relevant to THIS job; reorder, never fabricate.
- Use the job's keywords ONLY where the evidence supports them.
- NO keyword stuffing.
- If the evidence mentions a restriction (e.g. "internal name must not be disclosed"),
  obey it strictly.

JOB: {title} at {company}
JOB REQUIREMENTS (must-have): {must_have}
JOB REQUIREMENTS (preferred): {preferred}

MASTER RESUME CONTENT:
{master}

VERIFIED EVIDENCE (only source of additional truth):
{evidence}

Return ONLY valid JSON:
{{
  "summary": "2-3 line professional summary tailored to this job",
  "skills": {{"Programming & Engineering": [...], "LLM & Generative AI": [...], "AI Systems": [...], "ML/DL": [...], "Data & Infrastructure": [...]}},
  "experience": [{{"employer": "...", "title": "...", "dates": "...", "location": "...", "bullets": ["..."]}}],
  "projects": [{{"name": "...", "tech": [...], "bullets": ["..."]}}],
  "certifications": [...],
  "education": [...],
  "changes": [{{"section": "summary|skills|experience|projects", "what": "what changed and why"}}]
}}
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


async def get_master_resume(user_id: int, db: AsyncSession) -> dict:
    """Build master resume content from the Career Brain (doc section 6/7 = truth source)."""
    from app.database.models.career import Candidate, Certification, Education, Experience, Project, Skill

    candidate = (await db.execute(select(Candidate).where(Candidate.user_id == user_id))).scalar_one_or_none()
    experience = (await db.execute(select(Experience).where(Experience.user_id == user_id).order_by(Experience.start_date.desc()))).scalars().all()
    projects = (await db.execute(select(Project).where(Project.user_id == user_id).order_by(Project.featured.desc()))).scalars().all()
    skills = (await db.execute(select(Skill).where(Skill.user_id == user_id))).scalars().all()
    certifications = (await db.execute(select(Certification).where(Certification.user_id == user_id))).scalars().all()
    education = (await db.execute(select(Education).where(Education.user_id == user_id))).scalars().all()

    def exp_bullets(e) -> list[str]:
        out = []
        if e.summary:
            for chunk in e.summary.split(". "):
                chunk = chunk.strip().rstrip(".")
                if len(chunk) > 25:
                    out.append(chunk + ".")
        return out[:6]

    return {
        "candidate": {
            "name": candidate.name if candidate else None,
            "current_role": candidate.current_role if candidate else None,
            "headline": (candidate.profile or {}).get("headline") if candidate else None,
            "contact": {
                "phone": (candidate.profile or {}).get("phone") if candidate else None,
                "email": (candidate.profile or {}).get("email") if candidate else None,
                "linkedin": (candidate.profile or {}).get("linkedin") if candidate else None,
            },
            "years_of_experience": (candidate.profile or {}).get("years_of_experience") if candidate else None,
        },
        "summary": (candidate.profile or {}).get("headline", "") if candidate else "",
        "experience": [
            {
                "employer": e.employer,
                "title": e.title,
                "dates": f"{e.start_date or ''} – {e.end_date or 'Present'}",
                "location": e.location,
                "bullets": exp_bullets(e),
            }
            for e in experience
        ],
        "projects": [
            {
                "name": p.name,
                "tech": p.technologies or [],
                "bullets": [p.description[:250] + "." if p.description else ""],
                "featured": p.featured,
            }
            for p in projects
        ],
        "skills": {s.category or "Other": [] for s in skills},
        "skills_flat": [s.name for s in skills],
        "certifications": [c.name for c in certifications],
        "education": [
            {"institution": e.institution, "degree": e.degree, "field": e.field, "years": f"{e.start_year or ''}-{e.end_year or ''}"}
            for e in education
        ],
    }


async def tailor_resume(job: Job, user: User, db: AsyncSession, force: bool = False) -> ResumeVersion:
    """Generate a tailored resume version for one job. Immutable; idempotent unless force."""
    if not force:
        existing = (
            await db.execute(
                select(ResumeVersion).where(
                    ResumeVersion.user_id == user.id,
                    ResumeVersion.job_id == job.id,
                    ResumeVersion.is_master == False,  # noqa: E712
                )
            )
        ).scalars().first()
        if existing:
            return existing

    # 1. master content (truth source)
    master = await get_master_resume(user.id, db)

    # 2. evidence retrieval (doc section 7)
    jd_text = f"{job.title}. {job.description or ''}"
    evidence_items = await search_evidence(user.id, jd_text[:500], db, limit=8)
    evidence_rows = (
        await db.execute(select(Evidence).where(Evidence.user_id == user.id))
    ).scalars().all()
    evidence_by_id = {e.id: e for e in evidence_rows}

    evidence_block = "\n".join(
        f"- [{e.get('skill')}] {e.get('evidence', '')[:250]}"
        + (f" | RESTRICTION: {evidence_by_id[e['id']].restrictions}" if e.get("id") in evidence_by_id and evidence_by_id[e["id"]].restrictions else "")
        for e in evidence_items
    ) or "- (no evidence retrieved)"

    # 3. JD analysis for must-have/preferred
    from app.database.models.intelligence import JDAnalysis

    analysis = (
        await db.execute(
            select(JDAnalysis).where(JDAnalysis.job_id == job.id, JDAnalysis.user_id == user.id)
        )
    ).scalar_one_or_none()
    must_have = analysis.must_have if analysis else []
    preferred = analysis.preferred if analysis else []

    # 4. generate via LLM
    client = LLMClient(ModelRouter().chat_config)
    prompt = (
        RESUME_PROMPT
        .replace("{title}", job.title)
        .replace("{company}", job.company_name)
        .replace("{must_have}", json.dumps(must_have)[:1200])
        .replace("{preferred}", json.dumps(preferred)[:600])
        .replace("{master}", json.dumps(master, default=str)[:6000])
        .replace("{evidence}", evidence_block[:3000])
    )
    raw = await client.chat([{"role": "user", "content": prompt}], temperature=0.2)
    content = _extract_json(raw)

    # 4b. candidate block is TRUTH from the Career Brain — never trust LLM output for it
    content["candidate"] = master["candidate"]
    # dates/employers also come from the master (LLM may not reproduce exactly)
    for i, exp in enumerate(content.get("experience", [])):
        for m_exp in master["experience"]:
            if exp.get("employer") == m_exp["employer"]:
                exp["dates"] = m_exp["dates"]
                exp["title"] = exp.get("title") or m_exp["title"]

    # 5. ATS validation (doc section 16): keyword coverage + structure checks
    ats_score = _ats_validate(content, job)

    version = ResumeVersion(
        user_id=user.id,
        job_id=job.id,
        label=f"{re.sub(r'[^a-z0-9]+', '_', job.company_name.lower())}_{re.sub(r'[^a-z0-9]+', '_', job.title.lower())[:40]}",
        plan={"must_have_count": len(must_have), "preferred_count": len(preferred), "evidence_count": len(evidence_items)},
        evidence_used=[e.get("id") for e in evidence_items if e.get("id")],
        changes={"entries": content.get("changes", [])},
        fit_context={"title": job.title, "company": job.company_name, "job_id": job.id},
        content_json=content,
        ats_score=ats_score,
        prompt_version=PROMPT_VERSION,
    )
    db.add(version)
    await db.commit()
    await db.refresh(version)
    log.info("resume_tailored", version_id=version.id, job_id=job.id, ats=ats_score)
    return version


def _ats_validate(content: dict, job: Job) -> int:
    """ATS validation (doc section 16): keyword coverage + structure completeness."""
    score = 60
    text = json.dumps(content).lower()

    # keyword coverage from the JD
    jd_words = set(re.findall(r"[a-z][a-z+#.]{2,}", (job.description or "").lower()))
    important = {w for w in jd_words if w in {"python", "sql", "rag", "llm", "genai", "langgraph", "langchain",
                                              "fastapi", "django", "docker", "aws", "pytorch", "transformers",
                                              "kubernetes", "cuda", "nlp", "agentic", "ml", "ai"}}
    if important:
        hits = sum(1 for w in important if w in text)
        score += int(30 * hits / len(important))

    # structure completeness
    if content.get("summary"):
        score += 3
    if content.get("experience"):
        score += 4
    if content.get("skills"):
        score += 3

    return min(100, score)


def diff_vs_master(master: dict, tailored: dict) -> dict:
    """Section-level diff vs master (doc section 17: 'show me what changed')."""
    changes = []
    if master.get("summary") != tailored.get("summary"):
        changes.append({"section": "summary", "change": "rewritten for this job"})
    master_skills = set(master.get("skills_flat") or [])
    t_skills = set()
    for v in (tailored.get("skills") or {}).values() if isinstance(tailored.get("skills"), dict) else []:
        t_skills.update(v)
    added = sorted(t_skills - master_skills)
    removed = sorted(master_skills - t_skills)
    if added:
        changes.append({"section": "skills", "added": added[:10]})
    if removed:
        changes.append({"section": "skills", "removed": removed[:10]})
    m_exp = {e.get("employer"): len(e.get("bullets", [])) for e in master.get("experience", [])}
    t_exp = {e.get("employer"): len(e.get("bullets", [])) for e in tailored.get("experience", [])}
    for emp, count in t_exp.items():
        if emp in m_exp and m_exp[emp] != count:
            changes.append({"section": "experience", "employer": emp, "bullets": f"{m_exp[emp]} -> {count}"})
    return {"changes": changes}
