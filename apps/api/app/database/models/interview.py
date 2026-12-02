"""Interview tables (doc section 33) — Sprint 10."""
import datetime as dt

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class InterviewPrep(Base):
    """Preparation pack per application/interview type (doc section 33)."""

    __tablename__ = "interview_prep"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    interview_type: Mapped[str] = mapped_column(String(32), default="technical")  # technical | behavioral | hr | mock

    jd_questions: Mapped[dict] = mapped_column(JSON, default=list)
    technical_topics: Mapped[dict] = mapped_column(JSON, default=list)
    behavioral_questions: Mapped[dict] = mapped_column(JSON, default=list)
    company_questions: Mapped[dict] = mapped_column(JSON, default=list)
    salary_guidance: Mapped[str | None] = mapped_column(Text, nullable=True)
    questions_to_ask: Mapped[dict] = mapped_column(JSON, default=list)
    weak_areas: Mapped[dict] = mapped_column(JSON, default=list)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)


class InterviewQuestion(Base):
    """Individual questions for mock-interview mode."""

    __tablename__ = "interview_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prep_id: Mapped[int] = mapped_column(ForeignKey("interview_prep.id"), index=True)
    question_type: Mapped[str] = mapped_column(String(32))  # jd | behavioral
    question: Mapped[str] = mapped_column(Text)
    topic: Mapped[str | None] = mapped_column(String(128), nullable=True)
    answer_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    asked: Mapped[bool] = mapped_column(default=False)  # mock-interview progress
