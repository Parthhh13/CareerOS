"""Application preparation service (doc sections 19, 20, 21, 46).

Prepare ≠ submit. Answers come from the Answer Bank + profile with confidence
gates: unknown → needs_input, NEVER guessed (doc section 20).
Duplicate protection: already-applied canonical jobs are blocked (doc section 46).
"""
import hashlib

from app.core.logging import get_logger
from app.database.models.applications import Application, ApplicationAnswer
from app.database.models.career import AnswerBankItem, Candidate
from app.database.models.jobs import Job
from app.database.models.resume_models import ResumeVersion
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

log = get_logger(__name__)

# Confidence gate (doc section 20): below this → needs_input, never guess
SAFE_CONFIDENCE = 80


def application_fingerprint(user_id: int, job_id: int) -> str:
    """Idempotency key: user + canonical job (doc section 46)."""
    return hashlib.sha256(f"{user_id}|{job_id}".encode()).hexdigest()[:16]


async def find_existing_application(user_id: int, job_id: int, db: AsyncSession) -> Application | None:
    """Duplicate protection (doc section 46): 'Already applied on X. I won't submit another.'"""
    return (
        await db.execute(
            select(Application).where(
                Application.user_id == user_id,
                Application.job_id == job_id,
                Application.status.notin_(["CLOSED", "REJECTED"]),
            )
        )
    ).scalar_one_or_none()


def _match_answer_bank(question: str, bank: list[AnswerBankItem]) -> AnswerBankItem | None:
    """Match an application question to the best Answer Bank entry."""
    low = question.lower()
    best, best_score = None, 0
    for item in bank:
        qlow = item.question.lower()
        # token overlap scoring
        q_tokens = set(low.split()) - {"what", "is", "your", "are", "you", "do", "the", "of", "in", "a"}
        b_tokens = set(qlow.split()) - {"what", "is", "your", "are", "you", "do", "the", "of", "in", "a"}
        overlap = len(q_tokens & b_tokens) / max(len(q_tokens | b_tokens), 1)
        if overlap > best_score:
            best, best_score = item, overlap
    return best if best_score >= 0.25 else None


async def prepare_application(job: Job, user_id: int, db: AsyncSession, force: bool = False) -> dict:
    """Prepare (never submit) an application package for one job."""
    # duplicate check (doc section 46)
    existing = await find_existing_application(user_id, job.id, db)
    if existing and not force:
        return {
            "already_prepared": True,
            "application_id": existing.id,
            "status": existing.status,
            "message": f"Application already prepared (#{existing.id}, status {existing.status}). Not duplicating.",
        }

    candidate = (await db.execute(select(Candidate).where(Candidate.user_id == user_id))).scalar_one_or_none()
    bank = (await db.execute(select(AnswerBankItem).where(AnswerBankItem.user_id == user_id, AnswerBankItem.confidence >= SAFE_CONFIDENCE))).scalars().all()

    profile = (candidate.profile or {}) if candidate else {}

    # recurring questions the system can answer from profile/bank (doc section 19)
    questions = _generate_questions(job, profile)
    answers: list[dict] = []
    for q in questions:
        question_text = q["question"] if isinstance(q, dict) else q
        item = _match_answer_bank(question_text, bank)
        if item:
            answers.append({
                "question": question_text,
                "answer": item.answer,
                "source": "answer_bank",
                "confidence": item.confidence,
                "needs_input": False,
            })
        else:
            answers.append({
                "question": question_text,
                "answer": None,
                "source": "UNKNOWN",
                "confidence": 0,
                "needs_input": True,  # confidence gate: ask, never guess (doc section 20)
            })

    # pick the tailored resume for this job if it exists
    resume_version = (
        await db.execute(
            select(ResumeVersion).where(
                ResumeVersion.user_id == user_id,
                ResumeVersion.job_id == job.id,
            )
        )
    ).scalars().first()

    app = Application(
        user_id=user_id,
        job_id=job.id,
        resume_version_id=resume_version.id if resume_version else None,
        company_name=job.company_name,
        job_title=job.title,
        application_url=job.application_url,
        status="PREPARED",
        manual_apply=True,
        submitted_hash=application_fingerprint(user_id, job.id),
    )
    db.add(app)
    await db.flush()
    for a in answers:
        db.add(ApplicationAnswer(application_id=app.id, **a))
    await db.commit()
    await db.refresh(app)

    needs = sum(1 for a in answers if a["needs_input"])
    log.info("application_prepared", application_id=app.id, job_id=job.id, needs_input=needs)
    return {
        "already_prepared": False,
        "application_id": app.id,
        "status": app.status,
        "answers": answers,
        "needs_input": needs,
        "total_questions": len(answers),
        "resume_version_id": resume_version.id if resume_version else None,
        "message": f"Application prepared (#{app.id}) — {len(answers) - needs}/{len(answers)} answered, {needs} need your input. Nothing submitted.",
    }


def _generate_questions(job: Job, profile: dict) -> list[dict]:
    """Standard Indian application questions (doc section 19)."""
    qs = [
        "Are you authorized to work in India?",
        "What is your notice period?",
        "How many years of experience do you have?",
        "What are your salary expectations?",
        "Are you willing to relocate?",
        "Have you worked with LLMs?",
        "Have you worked with RAG?",
    ]
    if job.yoe_required and job.yoe_required > 0:
        qs.append(f"Do you have {job.yoe_required:g}+ years of relevant experience?")
    return qs
