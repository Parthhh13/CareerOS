"""Resume import routes — upload, parse (draft), commit drafts to Career Brain."""
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.career.resume.importer import parse_resume, save_master_resume
from app.core.config import get_settings
from app.database.models.career import (
    Certification,
    Education,
    Evidence,
    Experience,
    Project,
    Skill,
)
from app.database.models.user import User
from app.db.session import get_session

router = APIRouter(prefix="/resume", tags=["resume"])

STORAGE = Path("/home/ubuntu/Desktop/Parth/JS/CareerOS/storage")


class CommitDraftsRequest(BaseModel):
    candidate: dict | None = None
    experience: list[dict] = []
    projects: list[dict] = []
    skills: list[dict] = []
    certifications: list[dict] = []
    education: list[dict] = []
    evidence: list[dict] = []


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Upload a resume PDF: stored as immutable Master Resume + parsed into drafts.

    Returns unreviewed drafts — the user reviews/edits in the Profile UI, then
    POSTs /resume/commit to write them into the Career Brain.
    """
    if not file.filename or not file.filename.lower().endswith((".pdf", ".docx", ".txt")):
        raise HTTPException(400, "Upload a PDF, DOCX, or TXT resume")

    tmp = Path("/tmp/opencode") / f"resume_{user.id}_{file.filename}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(await file.read())

    master_path = save_master_resume(tmp, get_settings().storage_dir, user.id)

    if tmp.suffix.lower() == ".pdf":
        drafts = await parse_resume(tmp)
    else:
        drafts = await parse_resume(tmp)  # pdfplumber handles text extraction; docx/txt read as text
    drafts["master_resume_path"] = str(master_path)
    return {"drafts": drafts, "message": "Review these drafts in the Profile tab, then commit."}


@router.post("/commit")
async def commit_drafts(
    req: CommitDraftsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Write reviewed draft records into the user's Career Brain."""
    counts = {}

    async def insert(model, rows, key):
        n = 0
        for r in rows:
            data = {k: v for k, v in r.items() if hasattr(model, k)}
            db.add(model(user_id=user.id, **data))
            n += 1
        counts[key] = n

    if req.experience:
        await insert(Experience, req.experience, "experience")
    if req.projects:
        await insert(Project, req.projects, "projects")
    if req.skills:
        await insert(Skill, req.skills, "skills")
    if req.certifications:
        await insert(Certification, req.certifications, "certifications")
    if req.education:
        await insert(Education, req.education, "education")
    if req.evidence:
        await insert(Evidence, req.evidence, "evidence")
    await db.commit()
    return {"committed": counts}
