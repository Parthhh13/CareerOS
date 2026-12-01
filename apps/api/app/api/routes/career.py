"""Career Brain CRUD — user-scoped (Sprint 2 Profile tab backend).

Every read/write is scoped to the authenticated user's user_id.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.database.models.career import (
    AnswerBankItem,
    Candidate,
    CandidatePreference,
    Certification,
    Education,
    Evidence,
    Experience,
    Project,
    Skill,
)
from app.database.models.user import User
from app.db.session import get_session

router = APIRouter(prefix="/career", tags=["career"])


# ---------- schemas ----------
class CandidateIn(BaseModel):
    name: str
    current_role: str | None = None
    profile: dict = {}


class ExperienceIn(BaseModel):
    employer: str
    title: str
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    summary: str | None = None


class ProjectIn(BaseModel):
    name: str
    description: str | None = None
    role: str | None = None
    experience_id: int | None = None
    start_date: str | None = None
    end_date: str | None = None
    technologies: list[str] = []


class SkillIn(BaseModel):
    name: str
    category: str | None = None
    proficiency: str | None = None
    years: float | None = None


class EvidenceIn(BaseModel):
    skill: str
    evidence: str
    project: str | None = None
    context: str | None = None
    proficiency: str | None = None
    keywords: list[str] = []
    resume_bullets: list[str] = []
    source: str | None = None
    restrictions: str | None = None
    confidence: int = 100
    verified: bool = False


class CertificationIn(BaseModel):
    name: str
    issuer: str | None = None
    issue_date: str | None = None
    credential_id: str | None = None


class EducationIn(BaseModel):
    institution: str
    degree: str
    field: str | None = None
    start_year: str | None = None
    end_year: str | None = None


class AnswerIn(BaseModel):
    question: str
    answer: str
    answer_type: str = "short"
    source: str | None = None
    confidence: int = 100
    verified: bool = True


class PreferenceIn(BaseModel):
    category: str
    key: str
    value: dict = {}
    source: str = "user"


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


# ---------- candidate profile ----------
@router.get("/profile")
async def get_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
    row = (await db.execute(select(Candidate).where(Candidate.user_id == user.id))).scalar_one_or_none()
    if row is None:
        return {"profile": None}
    return {"profile": {"id": row.id, "name": row.name, "current_role": row.current_role, "profile": row.profile}}


@router.put("/profile")
async def upsert_profile(
    req: CandidateIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    row = (await db.execute(select(Candidate).where(Candidate.user_id == user.id))).scalar_one_or_none()
    if row is None:
        row = Candidate(user_id=user.id, name=req.name, current_role=req.current_role, profile=req.profile)
        db.add(row)
    else:
        row.name = req.name
        row.current_role = req.current_role
        row.profile = req.profile
    await db.commit()
    await db.refresh(row)
    await audit.action("PROFILE_UPDATE", actor="user", user_id=user.id, parameters={"fields": list(req.profile.keys())})
    return {"profile": {"id": row.id, "name": row.name, "current_role": row.current_role, "profile": row.profile}}


# ---------- generic CRUD factory for list/create/get/update/delete ----------
def _crud(model, schema, name: str):
    async def list_items(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)) -> dict:
        rows = (await db.execute(select(model).where(model.user_id == user.id).order_by(model.id))).scalars().all()
        return {name: [_to_dict(r) for r in rows]}

    async def create(
        req: schema, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
    ) -> dict:
        row = model(user_id=user.id, **req.model_dump())
        db.add(row)
        await db.commit()
        await db.refresh(row)
        await audit.action(f"{name.upper()}_CREATE", actor="user", user_id=user.id, parameters={"id": row.id})
        return {name.removesuffix("s"): _to_dict(row)}

    async def get_one(
        item_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
    ) -> dict:
        row = await _get_scoped(db, model, user.id, item_id)
        if row is None:
            raise _not_found()
        return {name.removesuffix("s"): _to_dict(row)}

    async def update(
        item_id: int, req: schema, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
    ) -> dict:
        row = await _get_scoped(db, model, user.id, item_id)
        if row is None:
            raise _not_found()
        for k, v in req.model_dump().items():
            setattr(row, k, v)
        await db.commit()
        await db.refresh(row)
        await audit.action(f"{name.upper()}_UPDATE", actor="user", user_id=user.id, parameters={"id": item_id})
        return {name.removesuffix("s"): _to_dict(row)}

    async def delete(
        item_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
    ) -> dict:
        row = await _get_scoped(db, model, user.id, item_id)
        if row is None:
            raise _not_found()
        await db.delete(row)
        await db.commit()
        await audit.action(f"{name.upper()}_DELETE", actor="user", user_id=user.id, parameters={"id": item_id})
        return {"deleted": item_id}

    return list_items, create, get_one, update, delete


async def _get_scoped(db: AsyncSession, model, user_id: int, item_id: int):
    return (
        await db.execute(select(model).where(model.user_id == user_id, model.id == item_id))
    ).scalar_one_or_none()


def _to_dict(row) -> dict:
    out = {}
    for col in row.__table__.columns:
        val = getattr(row, col.name)
        if col.name in ("created_at", "updated_at") and val is not None:
            out[col.name] = val.isoformat()
        else:
            out[col.name] = val
    return out


experience_list, experience_create, experience_get, experience_update, experience_delete = _crud(Experience, ExperienceIn, "experience")
project_list, project_create, project_get, project_update, project_delete = _crud(Project, ProjectIn, "projects")
skill_list, skill_create, skill_get, skill_update, skill_delete = _crud(Skill, SkillIn, "skills")
evidence_list, evidence_create, evidence_get, evidence_update, evidence_delete = _crud(Evidence, EvidenceIn, "evidence")
certification_list, certification_create, certification_get, certification_update, certification_delete = _crud(Certification, CertificationIn, "certifications")
education_list, education_create, education_get, education_update, education_delete = _crud(Education, EducationIn, "education")
answer_list, answer_create, answer_get, answer_update, answer_delete = _crud(AnswerBankItem, AnswerIn, "answers")
preference_list, preference_create, preference_get, preference_update, preference_delete = _crud(CandidatePreference, PreferenceIn, "preferences")

routes = [
    ("/experience", experience_list, "GET"),
    ("/experience", experience_create, "POST"),
    ("/experience/{item_id}", experience_get, "GET"),
    ("/experience/{item_id}", experience_update, "PUT"),
    ("/experience/{item_id}", experience_delete, "DELETE"),
    ("/projects", project_list, "GET"),
    ("/projects", project_create, "POST"),
    ("/projects/{item_id}", project_get, "GET"),
    ("/projects/{item_id}", project_update, "PUT"),
    ("/projects/{item_id}", project_delete, "DELETE"),
    ("/skills", skill_list, "GET"),
    ("/skills", skill_create, "POST"),
    ("/skills/{item_id}", skill_get, "GET"),
    ("/skills/{item_id}", skill_update, "PUT"),
    ("/skills/{item_id}", skill_delete, "DELETE"),
    ("/evidence", evidence_list, "GET"),
    ("/evidence", evidence_create, "POST"),
    ("/evidence/{item_id}", evidence_get, "GET"),
    ("/evidence/{item_id}", evidence_update, "PUT"),
    ("/evidence/{item_id}", evidence_delete, "DELETE"),
    ("/certifications", certification_list, "GET"),
    ("/certifications", certification_create, "POST"),
    ("/certifications/{item_id}", certification_get, "GET"),
    ("/certifications/{item_id}", certification_update, "PUT"),
    ("/certifications/{item_id}", certification_delete, "DELETE"),
    ("/education", education_list, "GET"),
    ("/education", education_create, "POST"),
    ("/education/{item_id}", education_get, "GET"),
    ("/education/{item_id}", education_update, "PUT"),
    ("/education/{item_id}", education_delete, "DELETE"),
    ("/answers", answer_list, "GET"),
    ("/answers", answer_create, "POST"),
    ("/answers/{item_id}", answer_get, "GET"),
    ("/answers/{item_id}", answer_update, "PUT"),
    ("/answers/{item_id}", answer_delete, "DELETE"),
    ("/preferences", preference_list, "GET"),
    ("/preferences", preference_create, "POST"),
    ("/preferences/{item_id}", preference_get, "GET"),
    ("/preferences/{item_id}", preference_update, "PUT"),
    ("/preferences/{item_id}", preference_delete, "DELETE"),
]

for path, handler, method in routes:
    if method == "GET":
        router.get(path)(handler)
    elif method == "POST":
        router.post(path)(handler)
    elif method == "PUT":
        router.put(path)(handler)
    elif method == "DELETE":
        router.delete(path)(handler)
