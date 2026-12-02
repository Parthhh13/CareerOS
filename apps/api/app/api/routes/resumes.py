"""Resume tailoring API (doc sections 16, 17, 18)."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.career.resume.generator import diff_vs_master, get_master_resume, tailor_resume
from app.career.resume.renderer import render_docx
from app.core.audit import audit
from app.core.config import get_settings
from app.database.models.jobs import Job
from app.database.models.resume_models import CoverNote, ResumeVersion
from app.database.models.user import User
from app.db.session import get_session

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.get("/master")
async def master(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    """Master resume content built from the Career Brain (truth source)."""
    return {"master": await get_master_resume(user.id, db)}


class TailorRequest(BaseModel):
    force: bool = False


@router.post("/tailor/{job_id}")
async def tailor(
    job_id: int,
    req: TailorRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Tailor a resume for one job (evidence-grounded, immutable version)."""
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    force = bool(req.force if req else False)
    version = await tailor_resume(job, user, db, force=force)

    # render DOCX
    storage = Path(get_settings().storage_dir) / f"user_{user.id}" / "resumes"
    file_path = storage / f"{version.label}_v{version.id}.docx"
    if not file_path.exists() and version.content_json:
        render_docx(version.content_json, file_path)
        version.file_path = str(file_path)
        await db.commit()

    await audit.action(
        "RESUME_TAILORED", actor="user", user_id=user.id,
        parameters={"job_id": job_id}, results={"version_id": version.id, "ats": version.ats_score},
    )

    # diff vs master (doc section 17)
    master = await get_master_resume(user.id, db)
    diff = diff_vs_master(master, version.content_json)

    return {
        "version": {
            "id": version.id,
            "label": version.label,
            "ats_score": version.ats_score,
            "file_path": version.file_path,
            "content": version.content_json,
            "evidence_used": version.evidence_used,
        },
        "diff": diff,
        "message": "Tailored resume ready — every claim grounded in your Evidence Bank.",
    }


@router.get("")
async def list_versions(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    rows = (
        await db.execute(
            select(ResumeVersion).where(ResumeVersion.user_id == user.id).order_by(ResumeVersion.id.desc())
        )
    ).scalars().all()
    return {
        "versions": [
            {"id": v.id, "label": v.label, "job_id": v.job_id, "ats_score": v.ats_score,
             "file_path": v.file_path, "created_at": v.created_at.isoformat()}
            for v in rows
        ]
    }


@router.get("/{version_id}")
async def get_version(
    version_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    v = await db.get(ResumeVersion, version_id)
    if v is None or v.user_id != user.id:
        raise HTTPException(404, "Version not found")
    return {
        "version": {
            "id": v.id, "label": v.label, "job_id": v.job_id, "ats_score": v.ats_score,
            "content": v.content_json, "changes": v.changes, "evidence_used": v.evidence_used,
            "file_path": v.file_path,
        }
    }


@router.get("/{version_id}/diff")
async def version_diff(
    version_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """'Show me what changed' (doc section 17)."""
    v = await db.get(ResumeVersion, version_id)
    if v is None or v.user_id != user.id:
        raise HTTPException(404, "Version not found")
    master = await get_master_resume(user.id, db)
    return {"diff": diff_vs_master(master, v.content_json)}


class CoverRequest(BaseModel):
    tone: str = "confident"
    force: bool = False


@router.post("/cover-note/{job_id}")
async def create_cover_note(
    job_id: int,
    req: CoverRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Short job-specific cover note (doc section 18) — no generic essays."""
    from app.core.models import LLMClient, ModelRouter
    from app.intelligence.embeddings.service import search_evidence

    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    tone = req.tone if req else "confident"

    existing = (
        await db.execute(
            select(CoverNote).where(CoverNote.user_id == user.id, CoverNote.job_id == job_id, CoverNote.tone == tone)
        )
    ).scalar_one_or_none()
    if existing and not (req.force if req else False):
        return {"cover_note": {"id": existing.id, "content": existing.content, "tone": existing.tone}}

    evidence_items = await search_evidence(user.id, f"{job.title}. {job.description or ''}"[:400], db, limit=4)
    strengths = "; ".join(f"{e.get('skill')}: {e.get('evidence', '')[:100]}" for e in evidence_items[:3])

    client = LLMClient(ModelRouter().chat_config)
    prompt = (
        "Write a SHORT job-specific cover note (max 120 words). Rules: concise, personalized, "
        f"professional, {tone} (not desperate), truthful, role-specific. Use ONLY the evidence below — "
        "never invent. No generic openings.\n\n"
        f"JOB: {job.title} at {job.company_name}\n"
        f"CANDIDATE'S VERIFIED STRENGTHS:\n{strengths or '(none retrieved)'}"
    )
    content = await client.chat([{"role": "user", "content": prompt}], temperature=0.3)

    note = CoverNote(user_id=user.id, job_id=job_id, content=content, tone=tone)
    db.add(note)
    await db.commit()
    await db.refresh(note)
    await audit.action("COVER_NOTE_CREATED", actor="user", user_id=user.id, parameters={"job_id": job_id}, results={"id": note.id})
    return {"cover_note": {"id": note.id, "content": note.content, "tone": note.tone}}
