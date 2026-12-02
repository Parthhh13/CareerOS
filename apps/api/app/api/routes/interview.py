"""Interview agent API (doc section 33) — prep packs, story bank, mock mode."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.audit import audit
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.interview import InterviewPrep, InterviewQuestion
from app.database.models.user import User
from app.db.session import get_session
from app.workflows.interview.prep import generate_story, prepare_interview

router = APIRouter(prefix="/interview", tags=["interview"])


class PrepRequest(BaseModel):
    interview_type: str = "technical"  # technical | behavioral | hr | mock
    force: bool = False


@router.post("/prepare/{application_id}")
async def prepare(
    application_id: int,
    req: PrepRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Generate a full interview preparation pack (doc section 33)."""
    set_trace_id(new_trace_id())
    interview_type = req.interview_type if req else "technical"
    force = bool(req.force if req else False)
    result = await prepare_interview(application_id, user, db, interview_type=interview_type, force=force)
    if "error" in result:
        raise HTTPException(404, result["error"])
    await audit.action("INTERVIEW_PREP_GENERATED", actor="user", user_id=user.id,
                       parameters={"application_id": application_id, "type": interview_type},
                       results={"prep_id": result["prep"]["id"]})
    return result


class StoryRequest(BaseModel):
    topic: str


@router.post("/story")
async def story(
    req: StoryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """STAR-format story bank entry from verified evidence (doc section 33)."""
    set_trace_id(new_trace_id())
    result = await generate_story(req.topic, user, db)
    await audit.action("INTERVIEW_STORY_GENERATED", actor="user", user_id=user.id,
                       parameters={"topic": req.topic[:100]}, results={})
    return result


@router.get("/questions/{prep_id}")
async def questions(
    prep_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)
) -> dict:
    """Questions for mock-interview mode."""
    rows = (
        await db.execute(
            select(InterviewQuestion).where(InterviewQuestion.prep_id == prep_id).order_by(InterviewQuestion.id)
        )
    ).scalars().all()
    return {"questions": [{"id": q.id, "question": q.question, "type": q.question_type,
                           "topic": q.topic, "answer_hint": q.answer_hint, "asked": q.asked} for q in rows]}


class MockAnswerRequest(BaseModel):
    question_id: int
    answer: str


@router.post("/mock-answer")
async def mock_answer(
    req: MockAnswerRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Mock interview: LLM feedback on the user's practice answer (doc section 33)."""
    from app.core.models import LLMClient, ModelRouter

    q = await db.get(InterviewQuestion, req.question_id)
    if q is None:
        raise HTTPException(404, "Question not found")
    prep = await db.get(InterviewPrep, q.prep_id)
    if prep is None or prep.user_id != user.id:
        raise HTTPException(404, "Prep not found")

    q.asked = True
    await db.commit()

    client = LLMClient(ModelRouter().chat_config)
    feedback = await client.chat(
        [
            {
                "role": "user",
                "content": (
                    "You are an interview coach. Give brief, constructive feedback (max 100 words) on this "
                    "practice answer: what was strong, what to improve, one concrete suggestion.\n\n"
                    f"QUESTION: {q.question}\n"
                    f"(Expected to cite: {q.answer_hint or 'relevant experience'})\n\n"
                    f"CANDIDATE'S ANSWER:\n{req.answer[:1500]}"
                ),
            }
        ],
        temperature=0.3,
    )
    await audit.action("MOCK_ANSWER_FEEDBACK", actor="user", user_id=user.id,
                       parameters={"question_id": req.question_id}, results={})
    return {"feedback": feedback, "question": q.question}
